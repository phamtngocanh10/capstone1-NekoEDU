"""Offline regression tests; no SQL setup, migration, seed or database connection."""
from datetime import date
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.common.errors import AppError
from app.services import ai_service


class AdmissionsAvailability(unittest.TestCase):
    def context(self, months, *, available=True):
        snapshot = {'enrollment_monthly': [{'month': date.fromisoformat(month + '-01'), 'count': index}
                                          for index, month in enumerate(months)]}
        runtime = SimpleNamespace(data={'version': 'test-model'})
        with patch.object(ai_service, 'export_snapshot', return_value=snapshot), \
             patch.object(ai_service, 'source_status', return_value={'source':'NOT_IMPORTED','real_data_only':True}), \
             patch.object(ai_service, '_runtime', return_value=(None, runtime),
                          side_effect=None if available else AppError('Unavailable', 503)):
            return ai_service.admissions_context()

    def test_short_history_explains_forecasts_are_unavailable(self):
        data = self.context(['2026-06', '2026-07', '2026-08', '2026-09'])
        self.assertEqual(data['status']['enrollment_months'], 4)
        self.assertIn('4 tháng', data['status']['forecast_reason'])
        self.assertIn('6 tháng liên tục', data['status']['forecast_reason'])
        self.assertEqual(len(data['history']), 4)
        self.assertEqual(data['history'][0]['value'], 0)  # Recorded zero is retained.

    def test_model_unavailable_is_not_reported_as_a_data_shortage(self):
        data = self.context([], available=False)
        self.assertFalse(data['status']['model_available'])
        self.assertIn('Chưa nạp được mô hình', data['status']['forecast_reason'])

    def test_six_gapped_months_are_not_accepted_as_complete_history(self):
        data = self.context(['2026-01', '2026-02', '2026-03', '2026-05', '2026-06', '2026-07'])
        self.assertIn('thiếu tháng', data['status']['forecast_reason'])

    def test_history_read_does_not_claim_a_forecast_was_published(self):
        data = self.context(['2026-01', '2026-02', '2026-03', '2026-04', '2026-05', '2026-06'])
        self.assertIn('Chưa có kết quả dự báo được công bố', data['status']['forecast_reason'])
        self.assertNotIn('forecasts', data)

    def test_active_roster_is_not_reported_as_full_admissions_history(self):
        snapshot = {'enrollment_monthly': [{'month':date(2026,9,1),'count':387}]}
        provenance = {'source':'USER_WORKBOOK','source_file':'actual.xlsx','data_as_of':'2026-09-30','real_data_only':True}
        with patch.object(ai_service,'export_snapshot',return_value=snapshot), \
             patch.object(ai_service,'source_status',return_value=provenance), \
             patch.object(ai_service,'_runtime',return_value=(None,SimpleNamespace(data={'version':'test'}))):
            data=ai_service.admissions_context()
        self.assertIn('chưa có toàn bộ lịch sử tuyển sinh',data['status']['forecast_reason'])
        self.assertEqual(data['status']['data_as_of'],'2026-09-30')


if __name__ == '__main__':
    unittest.main()
