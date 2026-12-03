"""Run integration fixtures in a separate SQL test database; never reset the app DB."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

BACKEND = Path(__file__).resolve().parents[1]
TEST_DATABASE = 'NekoRecipient_20261130_test'
BUSINESS = ('students', 'guardians', 'classes', 'class_enrollments', 'class_sessions',
            'attendances', 'assessments', 'assessment_results', 'tuition_invoices',
            'tuition_invoice_items', 'payments', 'finance_transactions', 'center_monthly_actuals')


def database_url(url, name):
    if 'odbc_connect' not in url.query:
        return url.set(database=name)
    # ODBC values may contain semicolons inside braces; retain them unchanged.
    raw = url.query['odbc_connect']
    parts, part, depth, index = [], '', 0, 0
    while index < len(raw):
        char = raw[index]
        if char == '{' and depth == 0:
            depth = 1
        elif char == '}' and depth:
            if index + 1 < len(raw) and raw[index + 1] == '}':
                part += '}}'; index += 2; continue
            depth = 0
        if char == ';' and not depth:
            parts.append(part); part = ''
        else:
            part += char
        index += 1
    if part:
        parts.append(part)
    parts = [value for value in parts if value.split('=', 1)[0].strip().upper() not in ('DATABASE', 'INITIAL CATALOG')]
    parts.append('DATABASE=' + name)
    return url.set(query={**url.query, 'odbc_connect': ';'.join(parts)})


def fingerprints(engine):
    result = {}
    with engine.connect() as connection:
        for table in BUSINESS:
            order = 'import_id,month' if table == 'center_monthly_actuals' else 'id'
            rows = connection.execute(text(f'SELECT * FROM [{table}] ORDER BY {order} FOR JSON PATH,INCLUDE_NULL_VALUES')).scalars()
            result[table] = hashlib.sha256(''.join(rows).encode('utf-8')).hexdigest()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--proof-only', action='store_true', help='Run payment/proof contracts in the same guarded test database.')
    parser.add_argument('--display-only', action='store_true', help='Run scoped customer display contracts in the guarded test database.')
    parser.add_argument('--schedule-only', action='store_true', help='Run recurring and existing calendar contracts in the guarded test database.')
    parser.add_argument('--payroll-only', action='store_true', help='Run payroll, staff scope and existing finance contracts in the guarded test database.')
    parser.add_argument('--foreign-only', action='store_true', help='Run foreign teaching allocation and class scope contracts in the guarded test database.')
    options = parser.parse_args()
    load_dotenv(BACKEND / '.env')
    application_url = make_url(os.environ['DATABASE_URL'])
    if not application_url.drivername.startswith('mssql'):
        raise SystemExit('Expected SQL Server.')
    application = create_engine(application_url)
    with application.connect() as connection:
        if connection.execute(text('SELECT DB_NAME()')).scalar_one().casefold() != 'neko_edu':
            raise SystemExit('Application database identity mismatch.')
    before = fingerprints(application)
    admin = create_engine(database_url(application_url, 'master'), isolation_level='AUTOCOMMIT')
    with admin.connect() as connection:
        if connection.execute(text('SELECT DB_NAME()')).scalar_one() != 'master':
            raise SystemExit('Master database identity mismatch.')
        existing = connection.execute(text('SELECT name FROM sys.databases WHERE name=:name'), {'name': TEST_DATABASE}).scalar_one_or_none()
        if not existing:
            connection.execute(text(f'CREATE DATABASE [{TEST_DATABASE}]'))
    admin.dispose()
    test_url = database_url(application_url, TEST_DATABASE).set(database=TEST_DATABASE)
    probe = create_engine(test_url)
    with probe.connect() as connection:
        actual = connection.execute(text('SELECT DB_NAME()')).scalar_one()
        if actual != TEST_DATABASE or not actual.endswith('_test'):
            raise SystemExit('Separate test database identity mismatch.')
    probe.dispose()
    environment = dict(os.environ, TEST_DATABASE_URL=test_url.render_as_string(hide_password=False), PYTHONIOENCODING='utf-8')
    print(f'Isolated integration target: {TEST_DATABASE}', flush=True)
    try:
        selection = (['tests/test_integration_foreign_plan.py','tests/test_integration_foreign_lecturer_scope.py',
            'tests/test_integration_recurring_schedule.py'] if options.foreign_only else
            ['tests/test_integration_payroll.py','tests/test_integration_salary_policy.py',
            'tests/test_integration_foreign_lecturer_scope.py','tests/test_integration_operations.py',
            'tests/test_integration_assistant.py','tests/test_integration_recurring_schedule.py'] if options.payroll_only else
            ['tests/test_integration_recurring_schedule.py','tests/test_schedules.py'] if options.schedule_only else
            ['tests/test_integration_student_portal.py', '-k', 'bootstrap_projects_customer_text or bootstrap_reads_only or published_grades or family_links'] if options.display_only else
            ['tests/test_integration_student_portal.py', '-k', 'payment or transfer or cash'] if options.proof_only else
            ['tests/test_integration_operations.py', 'tests/test_integration_student_portal.py', 'tests/test_payment_account.py'])
        result = subprocess.run([sys.executable, '-m', 'pytest', '-q', *selection,
            '--junitxml=.local-backups/recipient-workflow-results.xml'],
            cwd=BACKEND, env=environment, check=False)
    finally:
        unchanged = fingerprints(application) == before
        application.dispose()
        print(f'Actual application business tables unchanged: {unchanged}', flush=True)
        if not unchanged:
            raise SystemExit('Actual business tables changed during the test run; investigate concurrent writes.')
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
