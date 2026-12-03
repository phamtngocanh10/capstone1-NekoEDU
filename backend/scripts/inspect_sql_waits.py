"""Read database wait metadata only, without query parameters or SQL text."""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sqlalchemy import text
from app import create_app
from app.extensions import db

with create_app().app_context():
    rows=db.session.execute(text('''SELECT r.session_id,r.status,r.command,r.blocking_session_id,r.wait_type,
        r.wait_time,r.total_elapsed_time,s.host_process_id,s.open_transaction_count,
        s.transaction_isolation_level,s.program_name
        FROM sys.dm_exec_requests r JOIN sys.dm_exec_sessions s ON s.session_id=r.session_id
        WHERE r.database_id=DB_ID() AND r.session_id<>@@SPID ORDER BY r.blocking_session_id,r.session_id''')).mappings().all()
    sleepers=db.session.execute(text('''SELECT s.session_id,s.status,s.host_process_id,s.open_transaction_count,
        s.transaction_isolation_level,s.program_name FROM sys.dm_exec_sessions s
        WHERE s.is_user_process=1 AND s.database_id=DB_ID() AND s.open_transaction_count>0
        ORDER BY s.session_id''')).mappings().all()
    print(json.dumps({'requests':[dict(r) for r in rows],'open_transactions':[dict(r) for r in sleepers]},default=str))
