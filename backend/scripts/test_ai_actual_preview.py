"""Offline preview regressions using verified actual artifacts; no SQL connection."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

BACKEND = Path(__file__).resolve().parents[1]
AI_ROOT = BACKEND.parent / 'ai'
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(AI_ROOT))

from app.services import ai_service
from neko_ai import runtime


class ActualHeadcountPreview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = runtime.load_active_bundle(AI_ROOT)
        cls.monthly = json.loads((AI_ROOT / 'data/actual/finance_monthly.json').read_text(encoding='utf-8'))

    def preview(self, *, monthly=None, source_sha256=None):
        snapshot = {
            'as_of': '2026-09-30', 'source': 'USER_WORKBOOK',
            'finance_monthly': deepcopy(self.monthly if monthly is None else monthly),
            'enrollment_monthly': [], 'courses': [], 'students': [],
            'input_summary': {
                'source_sha256': source_sha256 or self.bundle.data['provenance']['source_sha256'],
                'data_as_of': '2026-09-30', 'registration_history_complete': False,
            },
        }
        with patch.object(ai_service, '_runtime', return_value=(runtime, self.bundle)), \
             patch.object(ai_service, 'export_snapshot', return_value=snapshot), \
             patch.object(ai_service, '_rule_alerts', return_value=([], [])):
            return ai_service.preview()

    def test_actual_headcount_is_separate_from_new_enrollment(self):
        result = self.preview()
        self.assertEqual(result['as_of'], '2026-09-30')
        self.assertEqual(len(result['history']['active_students']), 13)
        points = result['forecasts']['active_students']
        self.assertEqual([p['period'] for p in points], ['2026-10-01', '2026-11-01', '2026-12-01'])
        self.assertEqual([p['value'] for p in points], [418.8, 449.36, 477.23])
        self.assertTrue(all(p['input_last_month'] == '2026-09' for p in points))
        self.assertTrue(all(p['lower'] is None and p['upper'] is None for p in points))
        self.assertEqual(result['forecasts']['enrollment'], [])
        self.assertEqual(result['forecasts']['course'], [])
        self.assertEqual(result['forecasts']['finance'][0]['revenue'], 331315000.0)

    def test_unknown_headcount_is_not_zero_filled_or_forecast(self):
        monthly = deepcopy(self.monthly)
        monthly[3]['students'] = None
        result = self.preview(monthly=monthly)
        self.assertEqual(len(result['history']['active_students']), 12)
        self.assertNotIn('2025-12', [p['month'] for p in result['history']['active_students']])
        self.assertEqual(result['forecasts']['active_students'], [])
        self.assertEqual(len(result['forecasts']['finance']), 3)
        self.assertTrue(any('không thay dữ liệu thiếu bằng 0' in s for s in result['limitations']))

    def test_missing_headcount_field_is_not_fabricated(self):
        monthly = deepcopy(self.monthly)
        for row in monthly:
            row.pop('students')
        result = self.preview(monthly=monthly)
        self.assertEqual(result['history']['active_students'], [])
        self.assertEqual(result['forecasts']['active_students'], [])
        self.assertEqual(len(result['forecasts']['finance']), 3)

    def test_changed_headcount_rejects_stale_model_without_hiding_finance(self):
        monthly = deepcopy(self.monthly)
        monthly[-1]['students'] += 1
        result = self.preview(monthly=monthly)
        self.assertEqual(result['forecasts']['active_students'], [])
        self.assertEqual(len(result['forecasts']['finance']), 3)
        self.assertTrue(any('does not match' in s for s in result['limitations']))

    def test_different_source_rejects_all_forecasts(self):
        result = self.preview(source_sha256='different-workbook')
        self.assertEqual(result['forecasts']['active_students'], [])
        self.assertEqual(result['forecasts']['finance'], [])

    def test_recorded_zero_stays_an_observation(self):
        monthly = deepcopy(self.monthly)
        monthly[0]['students'] = 0
        result = self.preview(monthly=monthly)
        self.assertEqual(result['history']['active_students'][0]['value'], 0)
        self.assertEqual(result['forecasts']['active_students'], [])  # Changed history must be retrained.


if __name__ == '__main__':
    unittest.main()
