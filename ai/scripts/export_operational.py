"""Export completed SQL monthly aggregates for training; reject every SQL write."""
from __future__ import annotations

import argparse
import csv
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--as-of", type=date.fromisoformat,
                        default=datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date())
    args = parser.parse_args(argv)
    today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
    if args.as_of > today:
        parser.error("as-of cannot be in the future")
    cutoff = args.as_of.replace(day=1)
    backend = Path(__file__).resolve().parents[2] / "backend"
    sys.path.insert(0, str(backend))

    from dotenv import load_dotenv
    load_dotenv(backend / ".env")
    from app import create_app
    from app.extensions import db
    from sqlalchemy import event, text

    queries = {
        "enrollment_monthly.csv": (
            ["month", "count"],
            """SELECT DATEFROMPARTS(YEAR(e.enrolled_date),MONTH(e.enrolled_date),1) AS month,
                COUNT_BIG(*) AS count FROM class_enrollments e
                JOIN students s ON s.id=e.student_id JOIN classes c ON c.id=e.class_id
                WHERE e.enrolled_date<:cutoff AND s.student_code NOT LIKE 'DEMO-%'
                  AND c.class_code NOT LIKE 'DEMO-%'
                GROUP BY YEAR(e.enrolled_date),MONTH(e.enrolled_date) ORDER BY month"""),
        "finance_monthly.csv": (
            ["month", "revenue", "expenses"],
            """SELECT DATEFROMPARTS(YEAR(t.txn_date),MONTH(t.txn_date),1) AS month,
                SUM(CASE WHEN c.txn_type='INCOME' THEN t.amount ELSE 0 END) AS revenue,
                SUM(CASE WHEN c.txn_type='EXPENSE' THEN t.amount ELSE 0 END) AS expenses
                FROM finance_transactions t JOIN finance_categories c ON c.id=t.category_id
                WHERE t.txn_date<:cutoff
                GROUP BY YEAR(t.txn_date),MONTH(t.txn_date) ORDER BY month"""),
    }
    app = create_app()
    with app.app_context():
        def only_select(conn, cursor, statement, parameters, context, executemany):
            if not statement.lstrip().upper().startswith("SELECT "):
                raise RuntimeError("Training export permits SELECT statements only")

        event.listen(db.engine, "before_cursor_execute", only_select)
        try:
            database = db.session.execute(text("SELECT DB_NAME()")).scalar_one()
            exported = {}
            # Read everything successfully before creating any CSV.
            for filename, (columns, query) in queries.items():
                rows = [dict(row) for row in db.session.execute(
                    text(query), {"cutoff": cutoff}).mappings()]
                for row in rows:
                    row["month"] = row["month"].strftime("%Y-%m")
                exported[filename] = (columns, rows)
        finally:
            db.session.rollback()
            event.remove(db.engine, "before_cursor_execute", only_select)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    files = {}
    for filename, (columns, rows) in exported.items():
        path = args.output_dir / filename
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
        files[filename] = {"rows": len(rows), "first_month": rows[0]["month"] if rows else None,
                           "last_month": rows[-1]["month"] if rows else None,
                           "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    summary = {"source": "SQL_SERVER", "database": database, "as_of": args.as_of.isoformat(),
               "completed_month_cutoff": cutoff.isoformat(), "files": files,
               "policy": "SELECT only; no seed, migration or business-data writes; no personal fields",
               "enrollment_definition": "class registration events, excluding DEMO student/class codes",
               "finance_definition": "booked income and expense transactions",
               "missing_month_policy": "absent months are not filled with zero; trainer rejects gaps",
               "limitations": ["Business event dates are reconstructed from current records; late imports and cancellations are not a historical audit log.",
                               "SQL data can include seeded/imported project data; SQL origin does not establish real-world authenticity."]}
    (args.output_dir / "PROVENANCE.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
