"""Activate only the verified actual workbook run; archive prior demo inputs."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
CONFIRMED_SOURCE_SHA256 = 'e88542c3806bf774f5e43870344a786274d1632242840f7a9f85a636b05ecf42'
sys.path.insert(0, str(ROOT))
from neko_ai.runtime import VERSION, ModelBundle, forecast_series, history_sha256


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def activate(run_dir, source):
    run_dir, source = Path(run_dir).resolve(), Path(source).resolve()
    profile = json.loads((run_dir / 'profile.json').read_text(encoding='utf-8'))
    report = json.loads((run_dir / 'training_report.json').read_text(encoding='utf-8'))
    bundle = json.loads((run_dir / 'models/bundle.json').read_text(encoding='utf-8'))
    normalized = json.loads((run_dir / 'normalized_source.json').read_text(encoding='utf-8'))
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    if source_hash != CONFIRMED_SOURCE_SHA256 or report['reports']['tuition']['observation_end'] != '2026-09-30':
        raise ValueError('Only the workbook and observation cutoff explicitly confirmed by the user may be activated')
    if source_hash != profile['sha256'] or source_hash != report['source_sha256']:
        raise ValueError('Workbook checksum does not match the trained source')
    if any(profile['checks'].values()):
        raise ValueError('Source consistency checks failed')
    if profile['user_attestation'].get('kind') != 'actual_center_data_per_user':
        raise ValueError('Only explicitly confirmed actual-center data may be activated')
    if bundle.get('version') != VERSION or set(bundle['models']) != {'tuition', 'active_students', 'revenue', 'expenses'}:
        raise ValueError('Unexpected model bundle; no legacy enrollment artifact is permitted')
    created = datetime.now(timezone.utc).isoformat()
    bundle['provenance'] = {**profile['user_attestation'], 'source_type': 'provided_workbook',
                            'source_file': source.name, 'source_sha256': source_hash,
                            'observation_end': report['reports']['tuition']['observation_end']}
    bundle['usage'] = 'active_actual_workbook_only'
    bundle['activated_at'] = created
    # Preserve the experimental classifier for audit, but never expose it as a live score.
    bundle['models']['tuition']['serving_mode'] = 'rules'
    bundle['models']['tuition']['live_feature_contract'] = 'disabled_failed_deployment_gates'
    histories = {}
    for kind, column in [('active_students', 'students'), ('revenue', 'revenue'), ('expenses', 'expenses')]:
        history = [{'month': row['month'], 'value': row[column]} for row in normalized['finance_monthly']]
        model = bundle['models'][kind]
        if model['series_source'] != 'provided_workbook':
            raise ValueError(f'{kind} was trained on a different source')
        model['series_history_sha256'] = history_sha256(history)
        model['source_sha256'] = source_hash
        model['limitations'] = [item for item in model.get('limitations', [])
                                if not item.startswith('Team-provided spreadsheet provenance is unverified;')]
        model['limitations'].append('Actual center data confirmed by the provider; source observations end 2026-09-30.')
        histories[kind] = history
    serving = ModelBundle(bundle)
    for kind, history in histories.items():
        actual = forecast_series(serving, kind, history, 3, source_sha256=source_hash)
        expected = report['forecasts'][kind]['points']
        if len(actual['points']) != len(expected) or any(a['month'] != b['month'] or abs(a['value'] - b['value']) > .001
                for a, b in zip(actual['points'], expected)):
            raise ValueError(f'Active {kind} does not reproduce the independently saved run')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    backup = ROOT / '.local-backups' / ('before-actual-only-' + stamp)
    backup.mkdir(parents=True)
    # All targets are fixed descendants of AI_ROOT; preserve originals before retiring them.
    for relative in ['models', 'data/processed', 'data/operational', 'data/PROVENANCE.json']:
        original = ROOT / relative
        if original.exists():
            destination = backup / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(original), str(destination))
    active = ROOT / 'models'
    write_json(active / 'bundle.json', bundle)
    # Keep evaluation conclusions unchanged. Activation is a separate event/manifest.
    shutil.copy2(run_dir / 'training_report.json', active / 'training_report.json')
    actual_dir = ROOT / 'data/actual'
    write_json(actual_dir / 'finance_monthly.json', normalized['finance_monthly'])
    manifest = {'source_type': 'provided_workbook', 'source_file': source.name,
                'source_sha256': source_hash, 'observation_end': report['reports']['tuition']['observation_end'],
                'user_confirmed_actual_data': True, 'activated_at': created,
                'models': list(bundle['models']), 'legacy_fallback_allowed': False,
                'training_run': str(run_dir.relative_to(ROOT)),
                'bundle_sha256': hashlib.sha256((active / 'bundle.json').read_bytes()).hexdigest(),
                'finance_monthly_sha256': hashlib.sha256((actual_dir / 'finance_monthly.json').read_bytes()).hexdigest(),
                'source_counts': profile['counts'], 'backup': str(backup.relative_to(ROOT))}
    write_json(actual_dir / 'manifest.json', manifest)
    write_json(ROOT / 'data/PROVENANCE.json', manifest)
    (ROOT / 'runs/latest.txt').write_text(str(run_dir) + '\n', encoding='utf-8')
    print(json.dumps(manifest, ensure_ascii=True, indent=2))
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    args = parser.parse_args()
    activate(args.run_dir, args.source)
