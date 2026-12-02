import json

from app.database import check_database


if __name__ == "__main__":
    result = check_database()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result.get("connected") and result.get("read_only") else 1)

