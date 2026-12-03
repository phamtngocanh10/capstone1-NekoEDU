"""Create a local handoff snapshot, excluding environment secrets and archives.

Optional SQL COPY_ONLY backup uses the server's backup directory, verifies the
backup, then copies it into this workspace. Never restores or resets a database.
Private account credentials always remain outside the source ZIP.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import traceback
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

BACKEND = Path(__file__).resolve().parents[1]
PROJECT = BACKEND.parent
AI = PROJECT / 'ai'
EXCLUDED_DIRS = {'.git', '.venv', 'venv', 'node_modules', '.local-backups',
                 '__pycache__', '.pytest_cache', '.agents', '.codex', '.aws',
                 '.vscode', '.idea', '.fig-reference', '.cache', '.ruff_cache',
                 '.mypy_cache', 'htmlcov', 'logs', 'backups', 'outputs'}
EXCLUDED_SUFFIXES = {'.pyc', '.pyo', '.bak', '.log', '.zip', '.gz', '.db', '.sqlite'}


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def protect_directory(path):
    if os.name != 'nt':
        path.chmod(0o700)
        return
    who = subprocess.run(['whoami.exe', '/user', '/fo', 'csv', '/nh'],
                         capture_output=True, text=True, check=True)
    sid = next(csv.reader(io.StringIO(who.stdout.strip())))[1]
    if not re.fullmatch(r'S-1-\d+(?:-\d+)+', sid):
        raise RuntimeError('Cannot validate the current owner SID')
    subprocess.run(['icacls.exe', str(path), '/inheritance:r', '/grant:r',
                    '*' + sid + ':(OI)(CI)F'], capture_output=True, check=True)


def safe_files(root):
    for current, directories, files in os.walk(root, followlinks=False):
        directories[:] = sorted(d for d in directories if d not in EXCLUDED_DIRS
                                and not Path(current, d).is_symlink())
        for name in sorted(files):
            path = Path(current, name)
            if (path.is_symlink() or not path.resolve().is_relative_to(root.resolve())
                    or path.suffix.lower() in EXCLUDED_SUFFIXES or name == '.coverage'
                    or (name.lower().startswith('.env') and name.lower() != '.env.example')
                    or name.endswith('.local')):
                continue
            yield path


def source_files(manifest):
    files = {}
    for component in ('backend', 'frontend', 'database'):
        for path in safe_files(PROJECT / component):
            files[path.relative_to(PROJECT).as_posix()] = path
    for relative in ('neko_ai', 'scripts', 'tests', 'data/actual', 'models',
                     manifest['training_run'].replace('\\', '/'),
                     'runs/workbook-20261126-e88542c3'):
        root = (AI / relative).resolve()
        if not root.is_relative_to(AI.resolve()) or not root.is_dir():
            raise RuntimeError('Required actual AI source is missing or outside the project')
        for path in safe_files(root):
            files[path.relative_to(PROJECT).as_posix()] = path
    for name in ('README.md', 'requirements.txt', '.gitignore'):
        path = AI / name
        files[path.relative_to(PROJECT).as_posix()] = path
    output = AI / 'outputs/nekoedu-training-20261126'
    for name in ('Bao_cao_huan_luyen_AI_NekoEDU_20261126.xlsx', 'export_verification.json'):
        path = output / name
        if not path.is_file():
            raise RuntimeError('Required AI handoff report is missing')
        files[path.relative_to(PROJECT).as_posix()] = path
    return files


def sql_backup(destination, stamp):
    sys.path.insert(0, str(BACKEND))
    from app import create_app
    from app.extensions import db
    from sqlalchemy import text
    app = create_app()
    with app.app_context():
        identity = db.session.execute(text("SELECT DB_NAME(), CAST(SERVERPROPERTY('InstanceName') AS nvarchar(100))")).one()
        if identity[0] != 'NEKO_EDU' or identity[1] != 'SQLEXPRESS':
            raise RuntimeError('Unexpected SQL identity; no backup requested')
        directory = db.session.execute(text("SELECT CAST(SERVERPROPERTY('InstanceDefaultBackupPath') AS nvarchar(4000))")).scalar_one()
        revision = db.session.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
        if revision not in ('0017', '0018', '0019', '0020', '0021') or not directory:
            raise RuntimeError('Unexpected schema or missing SQL backup directory')
        db.session.rollback()
        server_path = Path(directory) / f'NEKO_EDU_Handoff_{stamp}_{uuid4().hex[:8]}.bak'
        raw = db.engine.raw_connection()
        try:
            connection = raw.driver_connection
            connection.rollback()
            connection.autocommit = True
            connection.timeout = 120
            cursor = connection.cursor()
            cursor.execute('BACKUP DATABASE [NEKO_EDU] TO DISK = ? WITH COPY_ONLY, CHECKSUM, INIT', str(server_path))
            while cursor.nextset():
                pass
            cursor.execute('RESTORE VERIFYONLY FROM DISK = ? WITH CHECKSUM', str(server_path))
            while cursor.nextset():
                pass
            cursor.close()
        finally:
            raw.close()
        target = destination / 'NEKO_EDU.bak'
        shutil.copyfile(server_path, target)
        if digest(server_path) != digest(target):
            raise RuntimeError('Copied SQL backup checksum mismatch')
        return {'file': target.name, 'bytes': target.stat().st_size, 'sha256': digest(target),
                'database': identity[0], 'revision': revision, 'copy_only': True,
                'restore_verifyonly_checksum': True, 'server_backup_path': str(server_path)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--with-database-backup', action='store_true')
    parser.add_argument('--workbook', type=Path, help='Optional original workbook; checksum must match the active manifest')
    args = parser.parse_args()
    manifest = json.loads((AI / 'data/actual/manifest.json').read_text(encoding='utf-8'))
    if manifest.get('legacy_fallback_allowed') is not False or not manifest.get('user_confirmed_actual_data'):
        raise RuntimeError('Active data provenance is not confirmed')
    sys.path.insert(0, str(AI))
    from neko_ai.runtime import load_active_bundle
    load_active_bundle(AI)  # Validate model, finance and provenance checksums before packaging.
    files = source_files(manifest)
    if args.workbook:
        if digest(args.workbook) != manifest['source_sha256']:
            raise RuntimeError('Workbook differs from the confirmed actual source')
        files['data-source/Nekoedudulieu.xlsx'] = args.workbook
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    output = BACKEND / '.local-backups' / 'handoff-20261130' / f'release-{stamp}'
    if not output.resolve().is_relative_to((BACKEND / '.local-backups').resolve()):
        raise RuntimeError('Output leaves the workspace backup directory')
    output.mkdir(parents=True, exist_ok=False)
    protect_directory(output)
    backup = sql_backup(output, stamp) if args.with_database_backup else None
    archive = output / 'NekoEDU-source.zip'
    records = []
    with ZipFile(archive, 'x', compression=ZIP_DEFLATED, compresslevel=6) as package:
        for name, path in sorted(files.items()):
            if '.local-backups/' in name or Path(name).name == '.env':
                raise RuntimeError('Private file entered the archive plan')
            content = path.read_bytes()
            checksum = hashlib.sha256(content).hexdigest()
            expected = {'ai/models/bundle.json': manifest['bundle_sha256'],
                        'ai/data/actual/finance_monthly.json': manifest['finance_monthly_sha256'],
                        'data-source/Nekoedudulieu.xlsx': manifest['source_sha256']}.get(name)
            if expected is not None and checksum != expected:
                raise RuntimeError('Actual artifact changed during packaging')
            if name == 'ai/data/actual/manifest.json' and json.loads(content) != manifest:
                raise RuntimeError('Active manifest changed during packaging')
            package.writestr(name, content)
            records.append({'file': name, 'bytes': len(content), 'sha256': checksum})
        package.writestr('MANIFEST.json', json.dumps({'created_at': datetime.now(timezone.utc).isoformat(),
            'source_file': manifest['source_file'], 'source_sha256': manifest['source_sha256'],
            'data_as_of': manifest['observation_end'], 'files': records}, ensure_ascii=False, indent=2))
    with ZipFile(archive) as package:
        if package.testzip() is not None:
            raise RuntimeError('Source ZIP verification failed')
        for record in records:
            if hashlib.sha256(package.read(record['file'])).hexdigest() != record['sha256']:
                raise RuntimeError('Source ZIP entry checksum mismatch')
    source_report = AI / 'outputs/nekoedu-training-20261126/Bao_cao_huan_luyen_AI_NekoEDU_20261126.xlsx'
    shutil.copyfile(source_report, output / source_report.name)
    result = {'created_at': datetime.now(timezone.utc).isoformat(), 'directory': str(output),
              'source_archive': {'file': archive.name, 'files': len(records), 'bytes': archive.stat().st_size,
                                 'sha256': digest(archive), 'zip_crc_verified': True},
              'actual_source': {'file': manifest['source_file'], 'sha256': manifest['source_sha256'],
                                'data_as_of': manifest['observation_end']},
              'database_backup': backup, 'environment_secrets_included': False,
              'private_account_credentials_included': False,
              'browser_visual_verification': 'NOT_COMPLETED_BROWSER_URL_DETECTION_UNAVAILABLE'}
    (output / 'handoff_manifest.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=True))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        # SQL errors can embed environment credentials; never print their arguments.
        frame = traceback.extract_tb(error.__traceback__)[-1]
        print(json.dumps({'ok': False, 'error_type': type(error).__name__,
                          'location': f'{Path(frame.filename).name}:{frame.lineno}',
                          'message': 'Handoff packaging stopped; inspect locally. No database was restored or reset.'}))
        raise SystemExit(1)
