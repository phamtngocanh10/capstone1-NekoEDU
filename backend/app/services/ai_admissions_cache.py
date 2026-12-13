"""Durable last-good AI02 responses in the existing audit log.

Only successful, validated responses are stored. Reads never refresh their age.
The database, service URL and source-data date bound reuse to the same context.
"""
import json
import logging
import math
from sqlalchemy import text
from app.extensions import db

logger = logging.getLogger(__name__)
ENTITY = 'AI02_LAST_GOOD'


def valid(key, value):
    if not isinstance(value, dict):
        return False
    def number(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0
    if key == 'ret':
        rate = value.get('overall_retention_rate_pct')
        return number(rate) and rate <= 100
    if key == 'cf':
        return all(isinstance(value.get(field), list) and value[field] and
                   all(isinstance(row, dict) and number(row.get(metric)) for row in value[field])
                   for field, metric in (('course_forecasts', 'predicted_total_students_next_course'),
                       ('year_12m_forecast', 'predicted_new_students'),
                       ('next_month_weekly_plan', 'predicted_enrollments')))
    if key == 'enr':
        return bool(value.get('forecasts')) and isinstance(value['forecasts'], list) and all(
            isinstance(row, dict) and row.get('month') and number(row.get('predicted_enrollments'))
            for row in value['forecasts'])
    return False


def last_good(key, result, *, base_url, data_as_of):
    ok, payload, code = result
    context = json.dumps([base_url, str(data_as_of), key], ensure_ascii=False)
    try:
        # A separate transaction must not commit or roll back the caller's work.
        with db.engine.begin() as conn:
            previous = conn.execute(text("""SELECT TOP 1 new_data,created_at FROM audit_logs
                WHERE entity_name=:entity AND JSON_VALUE(new_data,'$.context')=:context
                ORDER BY created_at DESC,id DESC"""), dict(entity=ENTITY, context=context)).mappings().first()
            stored = json.loads(previous['new_data']) if previous else None
            if ok and valid(key, payload):
                if not stored or stored.get('response') != payload:
                    conn.execute(text("""INSERT INTO audit_logs(action,entity_name,new_data)
                        VALUES('CREATE',:entity,:data)"""), dict(entity=ENTITY, data=json.dumps(
                            {'context': context, 'response': payload}, ensure_ascii=False, allow_nan=False)))
                return result, None
            if stored and valid(key, stored.get('response')):
                return (True, stored['response'], 200), previous['created_at'].isoformat()
    except Exception:
        logger.exception('Could not read/write last-good AI02 response')
    return ((False, payload, code) if ok and not valid(key, payload) else result), None
