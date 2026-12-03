"""Restore catalog grouping derived solely from the attested level labels.

This narrow repair never replaces/reimports student, money or class records.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from dotenv import dotenv_values
from sqlalchemy import create_engine, text

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from scripts.import_real_workbook import (
    SOURCE_SHA, ImportErrorSafe, assign_source_course_groups, emit, identity,
    load_source, require_identity,
)


def main():
    sys.stdout.reconfigure(encoding="utf8")
    digest, tables, _ = load_source(Path(r"C:\Users\ACER\Downloads\Nekoedudulieu.xlsx"))
    if digest != SOURCE_SHA:
        raise ImportErrorSafe("Actual source changed; refusing catalog repair.")
    engine = create_engine(dotenv_values(BACKEND/".env")["DATABASE_URL"], hide_parameters=True)
    folder = BACKEND / ".local-backups" / "real-data-import"
    target = folder / ("course-group-repair-"+datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")+".json")
    with engine.begin() as c:
        require_identity(identity(c), "NEKO_EDU")
        imported = c.execute(text("SELECT TOP 1 id,source_sha256,metadata_json FROM app_data_imports "
                                  "WHERE status='APPLIED' ORDER BY id DESC")).mappings().one()
        if imported["source_sha256"] != digest:
            raise ImportErrorSafe("Live import source differs from the supplied workbook.")
        before = {"groups": [dict(r) for r in c.execute(text("SELECT * FROM course_groups WITH(TABLOCKX,HOLDLOCK)")).mappings()],
                  "courses": [dict(r) for r in c.execute(text("SELECT id,course_code,group_id,curriculum_level "
                                                               "FROM courses WITH(TABLOCKX,HOLDLOCK)")).mappings()]}
        untouched = ["students", "classes", "tuition_invoices", "payments", "attendances", "assessment_results"]
        counts_before = {t: c.execute(text("SELECT COUNT(*) FROM "+t)).scalar_one() for t in untouched}
        target.write_text(json.dumps({"source_sha256": digest, "before": before,
                                     "business_counts_before": counts_before}, ensure_ascii=False, default=str, indent=2),encoding="utf8")
        assignment = assign_source_course_groups(c, tables)
        counts_after = {t: c.execute(text("SELECT COUNT(*) FROM "+t)).scalar_one() for t in untouched}
        actual = [dict(r) for r in c.execute(text("SELECT g.code,g.name,COUNT(DISTINCT co.id) levels,"
            "COUNT(DISTINCT cl.id) classes,COUNT(ce.id) students FROM course_groups g "
            "JOIN courses co ON co.group_id=g.id LEFT JOIN classes cl ON cl.course_id=co.id "
            "LEFT JOIN class_enrollments ce ON ce.class_id=cl.id AND ce.status='ACTIVE' "
            "GROUP BY g.code,g.name ORDER BY g.code")).mappings()]
        if counts_before != counts_after or len(actual) != 3 or sum(r["classes"] for r in actual) != 15 or sum(r["students"] for r in actual) != 387:
            raise ImportErrorSafe("Catalog repair count reconciliation failed.")
        metadata = json.loads(imported["metadata_json"])
        metadata["course_grouping"] = "Derived solely from source level prefixes; KINDY has no fabricated curriculum number"
        metadata["course_group_repair"] = {"source_sha256": digest, **assignment, "business_counts_unchanged": True}
        c.execute(text("UPDATE app_data_imports SET metadata_json=:metadata WHERE id=:id"),
                  {"id": imported["id"], "metadata": json.dumps(metadata, ensure_ascii=False)})
    emit("actual_course_groups_repaired", source_sha256=digest, import_id=imported["id"],
         groups=actual, assignments=assignment, business_counts_unchanged=True, backup=str(target))
    engine.dispose()


if __name__ == "__main__":
    main()
