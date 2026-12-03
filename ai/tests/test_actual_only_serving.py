"""Verify that serving cannot silently reuse demo data or unsafe ML features."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import unittest
import tempfile

from neko_ai import train
from neko_ai.runtime import ModelBundle, forecast_series, load_active_bundle, load_bundle, score_tuition

ROOT = Path(__file__).resolve().parents[1]


class ActualOnlyServing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = load_bundle(ROOT / 'models')
        cls.manifest = json.loads((ROOT / 'data/actual/manifest.json').read_text(encoding='utf-8'))
        cls.finance = json.loads((ROOT / 'data/actual/finance_monthly.json').read_text(encoding='utf-8'))
        cls.report = json.loads((ROOT / 'models/training_report.json').read_text(encoding='utf-8'))

    def history(self, kind):
        column = 'students' if kind == 'active_students' else kind
        return [{'month': row['month'], 'value': row[column]} for row in self.finance]

    def test_only_confirmed_workbook_is_active_for_this_runtime(self):
        self.assertEqual(self.bundle.data['provenance']['source_type'], 'provided_workbook')
        self.assertEqual(self.manifest['source_sha256'], self.report['source_sha256'])
        self.assertFalse(self.manifest['legacy_fallback_allowed'])
        # The separate FastAPI service owns data/processed. Its presence must not
        # change the workbook runtime's explicitly validated serving bundle.
        self.assertEqual(load_active_bundle(ROOT).data, self.bundle.data)
        self.assertNotIn('enrollment', self.bundle.data['models'])
        for filename, key in [('models/bundle.json', 'bundle_sha256'),
                              ('data/actual/finance_monthly.json', 'finance_monthly_sha256')]:
            self.assertEqual(hashlib.sha256((ROOT / filename).read_bytes()).hexdigest(), self.manifest[key])

    def test_matching_actual_history_reproduces_saved_projections(self):
        for kind in ('active_students', 'revenue', 'expenses'):
            actual = forecast_series(self.bundle, kind, self.history(kind), 3,
                                     source_sha256=self.manifest['source_sha256'])
            self.assertEqual(actual['method'], self.report['forecasts'][kind]['method'])
            for got, expected in zip(actual['points'], self.report['forecasts'][kind]['points']):
                self.assertEqual(got['month'], expected['month'])
                self.assertAlmostEqual(got['value'], expected['value'], places=3)
                self.assertIsNone(got['lower'])
                self.assertIsNone(got['upper'])

    def test_hash_or_observation_mismatch_disables_forecasts(self):
        history = self.history('revenue')
        for source_hash in (None, 'not-the-confirmed-workbook'):
            self.assertEqual(forecast_series(self.bundle, 'revenue', history, source_sha256=source_hash)['points'], [])
        changed = deepcopy(history)
        changed[-1]['value'] += 1
        self.assertEqual(forecast_series(self.bundle, 'revenue', changed,
            source_sha256=self.manifest['source_sha256'])['points'], [])

    def test_tuition_experiment_is_never_scored_using_legacy_payload(self):
        result = score_tuition(self.bundle, {'t7_status_code': 2, 't8_status_code': 2,
            'outstanding': 1000000, 'overdue_days': 31})
        self.assertEqual(result['action_risk'], 'HIGH')
        self.assertEqual(result['serving_mode'], 'rules')
        self.assertIsNone(result['probability'])
        self.assertFalse(result['experimental_ml'])

    def test_loading_an_old_archive_bundle_cannot_reenable_forecasts(self):
        legacy = deepcopy(self.bundle.data)
        legacy['provenance'] = {'archive_status': 'team-provided'}
        result = forecast_series(ModelBundle(legacy), 'revenue', self.history('revenue'),
                                 source_sha256=self.manifest['source_sha256'])
        self.assertEqual(result['points'], [])
        self.assertEqual(result['method'], 'unavailable')

    def test_legacy_training_entrypoint_is_disabled(self):
        with self.assertRaisesRegex(SystemExit, 'Legacy archive training is disabled'):
            train.main([])

    def test_serving_requires_manifest_and_detects_artifact_edits(self):
        self.assertEqual(load_active_bundle(ROOT).data['provenance']['source_sha256'], self.manifest['source_sha256'])
        with tempfile.TemporaryDirectory() as directory:
            temporary = Path(directory)
            with self.assertRaises(FileNotFoundError):
                load_active_bundle(temporary)
            (temporary / 'data/actual').mkdir(parents=True)
            (temporary / 'models').mkdir()
            (temporary / 'data/actual/manifest.json').write_text(json.dumps(self.manifest), encoding='utf-8')
            # A different byte sequence cannot silently replace a previously activated model.
            (temporary / 'models/bundle.json').write_text('{}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
                load_active_bundle(temporary)


if __name__ == '__main__':
    unittest.main()
