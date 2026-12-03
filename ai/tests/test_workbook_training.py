"""Meaningful time-boundary and artifact checks on the received workbook run."""
from collections import Counter
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import unittest

from neko_ai import train
from neko_ai.runtime import load_bundle, predict_classifier
from neko_ai.workbook_training import CUTOFF, FEATURES, RUN, prepare


class WorkbookTraining(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = json.loads((RUN / 'normalized_source.json').read_text(encoding='utf-8'))
        cls.report = json.loads((RUN / 'training_report.json').read_text(encoding='utf-8'))
        cls.records = prepare(cls.source)

    def test_future_payments_do_not_change_september_first_features(self):
        changed = deepcopy(self.source)
        for payment in changed['payments']:
            if str(payment['Ngày thanh toán']) >= '2026-09-01':
                payment['Số tiền trả/hoàn'] = 0
        original = {row['invoice_id']: row for row in self.records}
        for row in prepare(changed):
            if row['feature_as_of'] == '2026-09-01':
                self.assertEqual([row[name] for name in FEATURES], [original[row['invoice_id']][name] for name in FEATURES])

    def test_future_grades_do_not_change_invoice_features(self):
        changed = deepcopy(self.source)
        for score in changed['scores']:
            score['Điểm đạt'] = 0
        self.assertEqual(self.records, prepare(changed))

    def test_unmatured_or_undated_adjusted_invoices_are_not_given_negative_labels(self):
        for row in self.records:
            if row['label_as_of'] > CUTOFF.isoformat() or not row['eligible_strict_label']:
                self.assertIsNone(row['late_payment'])

    def test_outcome_dates_are_purged_at_every_training_boundary(self):
        split = self.report['reports']['tuition']['split']
        self.assertLess(split['train_July']['label_last'], split['validation_August']['feature_first'])
        self.assertLess(split['final_refit_before_September']['label_last'], split['test_September']['feature_first'])
        self.assertLessEqual(split['test_September']['label_last'], CUTOFF.isoformat())

    def test_saved_classifier_reproduces_predictions_and_confusion_matrix(self):
        bundle = load_bundle(RUN / 'models')
        predictions = train.read_csv(RUN / 'test_tuition_predictions.csv')
        lookup = {row['invoice_id']: row for row in self.records}
        matrix = [[0, 0], [0, 0]]
        model = bundle.data['models']['tuition']['model']
        for row in predictions:
            self.assertAlmostEqual(predict_classifier(model, lookup[row['invoice_id']]), float(row['score']), places=10)
            matrix[int(row['actual'])][int(row['predicted'])] += 1
        self.assertEqual(matrix, self.report['reports']['tuition']['test']['confusion_matrix_labels_0_1'])

    def test_every_invoice_has_one_disjoint_usage_and_alert_all_comparison(self):
        usage = train.read_csv(RUN / 'invoice_usage.csv')
        self.assertEqual(len(usage), len(self.source['invoices']))
        self.assertEqual(len({row['invoice_id'] for row in usage}), len(usage))
        self.assertEqual(Counter(row['usage'] for row in usage),
                         self.report['reports']['tuition']['invoice_usage_counts_disjoint'])
        tuition = self.report['reports']['tuition']
        model, baseline = tuition['test'], tuition['test_baselines']['alert_every_invoice']
        for metric in ('precision', 'recall', 'f1', 'confusion_matrix_labels_0_1'):
            self.assertEqual(model[metric], baseline[metric])

    def test_forecast_metrics_match_saved_held_out_points(self):
        for name in ('active_students', 'revenue', 'expenses'):
            report = self.report['reports'][name]
            for horizon, metrics in report['test']['horizons'].items():
                points = [row for row in report['test']['points'] if row['horizon'] == int(horizon)]
                self.assertEqual(len(points), metrics['n'])
                error = sum(abs(row['actual'] - row['predicted']) for row in points)
                self.assertAlmostEqual(error / len(points), metrics['mae'])
                self.assertAlmostEqual(error / sum(abs(row['actual']) for row in points), metrics['wape'])

    def test_headcount_is_not_published_as_new_enrollments(self):
        bundle = load_bundle(RUN / 'models')
        self.assertIn('active_students', bundle.data['models'])
        self.assertNotIn('enrollment', bundle.data['models'])
        self.assertFalse(self.report['serving_models_replaced'])
        self.assertEqual(self.report['database_writes'], 0)
        self.assertEqual(self.report['forecasts']['active_students']['points'][0]['month'], '2026-10')


if __name__ == '__main__':
    unittest.main()
