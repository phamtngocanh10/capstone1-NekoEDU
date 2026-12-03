"""Train a dated, reproducible experiment from the received Excel event data.

The original file and serving models are never overwritten. September outcomes
do not select model family, hyperparameters, preprocessing, or alert threshold.
"""
from __future__ import annotations

from collections import defaultdict
import argparse
from datetime import date, datetime, timedelta, timezone
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from . import train
from .runtime import VERSION, ModelBundle, forecast_series, predict_classifier

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / 'runs' / 'workbook-20261126-e88542c3'
CUTOFF = date(2026, 9, 30)  # Explicitly confirmed by user on 26 November.
LEVELS = ['KINDY', 'KID 1', 'KID 2', 'KID 3', 'KID 4', 'TEEN 1', 'TEEN 2', 'TEEN 3']
FEATURES = ['base_fee_cycle', 'sibling_discount_rate',
            'days_since_enrollment', 'previous_invoice_count', 'previous_outstanding',
            'previous_overdue_count', 'previous_mature_late_rate', 'attendance_observations_60d',
            'attendance_rate_60d'] + ['level_' + str(index) for index in range(len(LEVELS))]


def day(value):
    return date.fromisoformat(str(value)[:10])


def write_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def balance(invoice, payments, end_exclusive):
    total = 0.
    for payment in payments.get(invoice['Mã hóa đơn'], []):
        if day(payment['Ngày thanh toán']) < end_exclusive:
            sign = -1 if 'hoàn' in payment['Loại giao dịch'].lower() else 1
            total += sign * float(payment['Số tiền trả/hoàn'])
    return max(0., float(invoice['Số tiền phải thu']) - total)


def prepare(data):
    students = {row['student_id']: row for row in data['students']}
    class_levels = {row['Mã lớp']: row['Cấp độ'] for row in data['enrollments']}
    pay_map, invoice_map, attend_map = defaultdict(list), defaultdict(list), defaultdict(list)
    sessions = {row['Mã buổi học']: row for row in data['sessions']}
    for row in data['payments']:
        pay_map[row['Mã hóa đơn']].append(row)
    for row in data['invoices']:
        invoice_map[row['Mã học viên']].append(row)
    for row in data['attendance']:
        attend_map[row['Mã học viên']].append(row)
    result = []
    for invoice in data['invoices']:
        student_id = invoice['Mã học viên']
        student = students[student_id]
        issue = day(invoice['Ngày lập'])
        due = day(invoice['Hạn đóng'])
        label_date = due + timedelta(days=14)
        if invoice['Trạng thái hóa đơn'] != 'Hiệu lực':
            raise ValueError('Review cancelled/adjusted invoice handling before training')
        prior = [row for row in invoice_map[student_id] if day(row['Ngày lập']) < issue
                 and float(row['Giảm trừ khác']) == 0]
        mature_prior = [row for row in prior if day(row['Hạn đóng']) + timedelta(days=14) < issue]
        latest_prior = max(mature_prior, key=lambda row: day(row['Ngày lập']), default=None)
        observations = [row for row in attend_map[student_id]
                        if issue - timedelta(days=60) <= day(row['Ngày buổi học']) < issue
                        and sessions[row['Mã buổi học']]['Trạng thái buổi'] == 'Đã diễn ra']
        amount_base = float(invoice['Học phí gốc'])
        if amount_base <= 0:
            raise ValueError('Base fee must be positive for this feature contract')
        record = {'invoice_id': invoice['Mã hóa đơn'], 'student_id': student_id,
                  'feature_as_of': issue.isoformat(), 'label_as_of': label_date.isoformat(),
                  'month': issue.strftime('%Y-%m'),
                  'eligible_strict_label': float(invoice['Giảm trừ khác']) == 0,
                  'late_payment': (int(balance(invoice, pay_map, label_date + timedelta(days=1)) > 1)
                                   if label_date <= CUTOFF and float(invoice['Giảm trừ khác']) == 0 else None),
                  'recorded_status': invoice['Trạng thái học phí'],
                  'base_fee_cycle': amount_base, 'amount_due': float(invoice['Số tiền phải thu']),
                  'sibling_discount_rate': float(invoice['Giảm anh chị em']) / amount_base,
                  'other_discount_rate': float(invoice['Giảm trừ khác']) / amount_base,
                  'days_since_enrollment': (issue - day(student['start_date'])).days,
                  'previous_invoice_count': len(prior),
                  'previous_outstanding': sum(balance(row, pay_map, issue) for row in prior),
                  'previous_overdue_count': sum(day(row['Hạn đóng']) < issue and balance(row, pay_map, issue) > 1 for row in prior),
                  'previous_mature_late_rate': (sum(balance(row, pay_map, day(row['Hạn đóng']) + timedelta(days=15)) > 1
                                                   for row in mature_prior) / len(mature_prior) if mature_prior else None),
                  'attendance_observations_60d': len(observations),
                  'attendance_rate_60d': (sum(row['Trạng thái điểm danh'] in ('Có mặt', 'Đi trễ') for row in observations)
                                           / len(observations) if observations else None),
                  'previous_overdue_rule': int(balance(latest_prior, pay_map, day(latest_prior['Hạn đóng']) + timedelta(days=15)) > 1)
                                           if latest_prior else 0,
                  **{'level_' + str(index): int(class_levels[invoice['Mã lớp']] == level) for index, level in enumerate(LEVELS)}}
        if record['days_since_enrollment'] < 0:
            raise ValueError('Invoice feature date precedes the student start date')
        result.append(record)
    return sorted(result, key=lambda row: (row['feature_as_of'], row['invoice_id']))


def fit_classifier(rows, indices, features, candidate):
    X = np.asarray([[train.as_float(row.get(feature)) for feature in features] for row in rows])
    y = np.asarray([row['late_payment'] if row['late_payment'] is not None else -1 for row in rows])
    imputer = SimpleImputer(strategy='median', keep_empty_features=True).fit(X[indices])
    imputed = imputer.transform(X)
    if candidate.startswith('logistic_C'):
        scaler = StandardScaler().fit(imputed[indices])
        estimator = LogisticRegression(C=float(candidate.removeprefix('logistic_C')), class_weight='balanced',
                                       max_iter=2000, random_state=train.SEED)
        transformed = scaler.transform(imputed)
        estimator.fit(transformed[indices], y[indices])
        portable = train.export_linear(estimator, scaler, imputer.statistics_, features, 'logistic')
    else:
        estimator = RandomForestClassifier(n_estimators=150, max_depth=int(candidate.removeprefix('random_forest_depth')),
            min_samples_leaf=10, class_weight='balanced', random_state=train.SEED, n_jobs=1)
        transformed = imputed
        estimator.fit(transformed[indices], y[indices])
        portable = train.export_forest(estimator, imputer.statistics_)
        portable['features'] = features
    probabilities = estimator.predict_proba(transformed)[:, 1]
    return portable, probabilities


def classify(rows):
    eligible = lambda row: row['eligible_strict_label'] and row['late_payment'] is not None
    train_indices = [i for i, row in enumerate(rows) if eligible(row) and row['month'] == '2026-07' and row['label_as_of'] < '2026-08-01']
    validation = [i for i, row in enumerate(rows) if eligible(row) and row['month'] == '2026-08' and row['label_as_of'] < '2026-09-01']
    refit = [i for i, row in enumerate(rows) if eligible(row) and row['feature_as_of'] < '2026-09-01' and row['label_as_of'] < '2026-09-01']
    test = [i for i, row in enumerate(rows) if eligible(row) and row['month'] == '2026-09' and row['label_as_of'] <= CUTOFF.isoformat()]
    y = np.asarray([row['late_payment'] if row['late_payment'] is not None else -1 for row in rows])
    for label, indices in [('train', train_indices), ('validation', validation), ('test', test)]:
        if len(set(y[indices])) != 2:
            raise ValueError(f'{label} needs both observed outcomes')
    # Decide feature availability using July only. No September outcome is consulted.
    selected_features, rejected = [], {}
    for feature in FEATURES:
        values = [train.as_float(rows[i].get(feature)) for i in train_indices]
        observed = [value for value in values if np.isfinite(value)]
        if not observed:
            rejected[feature] = 'no_observed_July_training_values'
        elif len(set(observed)) < 2:
            rejected[feature] = 'constant_in_July_training'
        else:
            selected_features.append(feature)
    candidates = {}
    for name in ('logistic_C0.1', 'logistic_C1', 'logistic_C10', 'random_forest_depth2', 'random_forest_depth4'):
        _, probabilities = fit_classifier(rows, train_indices, selected_features, name)
        threshold = train.threshold_on_validation(y[validation], probabilities[validation])
        candidates[name] = {'validation': train.classification_metrics(y[validation], probabilities[validation], threshold),
                            'threshold': threshold}
    selected = max(candidates, key=lambda name: (candidates[name]['validation']['average_precision'], candidates[name]['validation']['f1']))
    # Final fit uses only labels available before the fixed September deployment date.
    portable, probabilities = fit_classifier(rows, refit, selected_features, selected)
    threshold = candidates[selected]['threshold']
    metrics = train.classification_metrics(y[test], probabilities[test], threshold)
    parity = max(abs(predict_classifier(portable, rows[i]) - probabilities[i]) for i in test)
    if parity > 1e-10:
        raise AssertionError('Portable artifact does not match the trained classifier')
    baselines = {
        'constant_prior_prevalence': train.classification_metrics(y[test], np.full(len(test), y[refit].mean()), .5),
        'previous_mature_invoice_rule': train.classification_metrics(y[test], np.asarray([rows[i]['previous_overdue_rule'] for i in test]), .5),
        'alert_every_invoice': train.classification_metrics(y[test], np.ones(len(test)), .5),
    }
    train_students = {rows[i]['student_id'] for i in refit}
    split = {}
    for name, indices in [('train_July', train_indices), ('validation_August', validation), ('final_refit_before_September', refit), ('test_September', test)]:
        split[name] = {'rows': len(indices), 'positives': int(y[indices].sum()),
                       'feature_first': min(rows[i]['feature_as_of'] for i in indices),
                       'feature_last': max(rows[i]['feature_as_of'] for i in indices),
                       'label_last': max(rows[i]['label_as_of'] for i in indices),
                       'invoice_ids_sha256': hashlib.sha256('\n'.join(rows[i]['invoice_id'] for i in indices).encode()).hexdigest()}
    predictions = [{'invoice_id': rows[i]['invoice_id'], 'student_id': rows[i]['student_id'],
                    'feature_as_of': rows[i]['feature_as_of'], 'label_as_of': rows[i]['label_as_of'],
                    'actual': rows[i]['late_payment'], 'score': float(probabilities[i]),
                    'predicted': int(probabilities[i] >= threshold),
                    'recorded_status': rows[i]['recorded_status'],
                    'seen_student': rows[i]['student_id'] in train_students} for i in test]
    excluded = [row for row in rows if row['label_as_of'] > CUTOFF.isoformat()]
    refit_set, test_set = set(refit), set(test)
    usage = []
    for index, row in enumerate(rows):
        if not row['eligible_strict_label']:
            reason = 'undated_other_adjustment'
        elif row['label_as_of'] > CUTOFF.isoformat():
            reason = 'outcome_not_mature_by_cutoff'
        elif index in refit_set:
            reason = 'final_refit'
        elif index in test_set:
            reason = 'September_test'
        else:
            reason = 'outcome_not_available_at_September_model_freeze'
        usage.append({'invoice_id': row['invoice_id'], 'month': row['month'], 'usage': reason})
    usage_counts = {reason: sum(row['usage'] == reason for row in usage) for reason in sorted({row['usage'] for row in usage})}
    write_csv(RUN / 'invoice_usage.csv', usage)
    limitations = [
        'One calendar month of final test; multiple invoices/student cohorts are not independent new centers.',
        'The student cohort overlaps the dataset inspected previously; this is not independent external validation.',
        'Event dates reconstruct historical features. Recording timestamps for all fields are unavailable, so late edits cannot be excluded.',
        'The target is insufficient money received by due+14, using transaction business dates; verification timestamps are unavailable and are not predicted.',
        'Primary evaluation excludes invoices with other deductions lacking effective dates. This retrospective subset does not establish performance on all invoices.',
        'Class-balanced classifier scores are not calibrated probabilities and are not approved for automatic financial action.',
    ]
    gates = ['no_independent_future_cohort_validation', 'feature_recording_timestamps_not_available']
    if metrics['positives'] < 20:
        gates.append('fewer_than_20_held_out_positive_invoices')
    if metrics['average_precision'] <= max(item['average_precision'] for item in baselines.values()):
        gates.append('does_not_beat_both_average_precision_baselines')
    if metrics['precision'] < .5 or metrics['recall'] < .5:
        gates.append('precision_or_recall_below_exploratory_gate')
    report = {'task': 'Received payments leave a balance greater than 1 VND at end of due date +14 days, on invoices without undated other deductions',
              'observation_end': CUTOFF.isoformat(), 'observation_end_confirmed_by_user': True,
              'prediction_time': 'invoice issue date, using only earlier business events',
              'split': split, 'features': selected_features, 'feature_candidates_rejected': rejected,
              'selection': 'July fit; August average precision then F1; threshold selected on August only; refit available July/August labels before September',
              'selected_candidate': selected, 'candidates': candidates, 'threshold': threshold, 'test': metrics,
              'test_baselines': baselines, 'portable_max_absolute_error': parity,
              'unmatured_invoice_count': len(excluded), 'unmatured_invoice_ids': [row['invoice_id'] for row in excluded],
              'undated_adjustment_invoice_count': sum(not row['eligible_strict_label'] for row in rows),
              'unknown_primary_label_count': sum(row['late_payment'] is None for row in rows),
              'invoice_usage_counts_disjoint': usage_counts,
              'July_extra_rows_available_at_final_refit': sum(rows[i]['month'] == '2026-07' and i not in set(train_indices) for i in refit),
              'fixed_feature_exclusions': {'amount_due': 'May include target-period deductions without effective timestamps',
                                          'other_discount_rate': 'May be determined from target-period attendance/cancellations',
                                          'current_payment_status': 'Target-period outcome, never a predictor',
                                          'September_test_scores': 'Published after September invoice issue dates'},
              'test_students_seen_before': sum(row['seen_student'] for row in predictions),
              'test_students_not_seen_before': sum(not row['seen_student'] for row in predictions),
              'serving_mode': 'rules', 'deployment_gate_failures': gates, 'limitations': limitations}
    artifact = {'method': selected, 'model': portable, 'threshold': threshold, 'serving_mode': 'rules',
                'target': report['task'], 'limitations': limitations, 'report': report}
    write_csv(RUN / 'test_tuition_predictions.csv', predictions)
    return artifact, report


def main():
    data = json.loads((RUN / 'normalized_source.json').read_text(encoding='utf-8'))
    profile = json.loads((RUN / 'profile.json').read_text(encoding='utf-8'))
    profile['user_attestation']['payment_history_complete_through'] = CUTOFF.isoformat()
    (RUN / 'profile.json').write_text(json.dumps(profile, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if any(profile['checks'].values()):
        raise ValueError('Resolve source consistency checks before training')
    features = prepare(data)
    write_csv(RUN / 'tuition_invoice_features.csv', features)
    artifact, tuition_report = classify(features)
    models, reports = {'tuition': artifact}, {'tuition': tuition_report}
    histories = {}
    for name, column in [('active_students', 'students'), ('revenue', 'revenue'), ('expenses', 'expenses')]:
        history = [{'month': row['month'], 'value': row[column]} for row in data['finance_monthly']]
        histories[name] = history
        model, report = train.train_series(history, name,
            {'file': profile['source_file'], 'sheet': 'BangThuChi_09_2025_09_2026', 'sha256': profile['sha256'],
             'rows': len(history), 'target_column': column, 'user_confirmed_actual_data': True}, 'provided_workbook')
        models[name], reports[name] = model, report
    finance_csv = RUN / 'finance_monthly.csv'
    write_csv(finance_csv, data['finance_monthly'])
    # Legacy/demo CSVs have been retired. They are never opened by normal training.
    prior_checks = {'status': 'not_loaded_actual_only_training',
                    'historical_comparison': 'See the preserved original experiment report; no legacy input is consumed.'}
    created = datetime.now(timezone.utc).isoformat()
    bundle_data = {'version': VERSION, 'experiment_id': 'received-workbook-20261126', 'created_at': created,
                   'usage': 'offline_experiment_not_published_to_SQL', 'models': models,
                   'provenance': profile['user_attestation'],
                   'limitations': ['Active-student headcount is not new enrollments; never publish it as ENROLLMENT_COUNT.',
                                   'No confirmed dropout or completed-course outcomes exist in this file.']}
    # Explicitly evaluate the fitted source models, not the runtime's live-source fallback.
    forecasts = {}
    for kind, history in histories.items():
        model = models[kind]
        forecasts[kind] = {'method': model['method'], 'source_last_month': history[-1]['month'],
                           'points': [{'month': train.next_month(history[-1]['month'], index + 1), 'value': value}
                                      for index, value in enumerate(train.forecast_candidate(history, model['candidate'], 3))],
                           'limitations': ['Short source series; future values are projections, not independently verified outcomes.']}
    summary = {'created_at': created, 'experiment_id': bundle_data['experiment_id'], 'source_file': profile['source_file'],
               'source_sha256': profile['sha256'], 'source_attestation': profile['user_attestation'],
               'environment': {'numpy': train.np.__version__, 'sklearn': train.sklearn.__version__},
               'reports': reports, 'prior_dataset_comparison': prior_checks, 'forecasts': forecasts,
               'not_trained': {'dropout': 'No confirmed dropout outcomes; all 387 current enrollments are active.',
                               'retention': 'No dated completed-course and subsequent enrollment outcomes.',
                               'new_enrollment_forecast': 'Current active-student roster is not a complete history of all registration events.'},
               'serving_models_replaced': False, 'database_writes': 0}
    model_dir = RUN / 'models'
    model_dir.mkdir(exist_ok=True)
    for path, payload in [(model_dir / 'bundle.json', bundle_data), (RUN / 'training_report.json', summary)]:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps({'tuition': {key: tuition_report[key] for key in ('selected_candidate', 'split', 'test', 'test_baselines',
                         'unmatured_invoice_count', 'deployment_gate_failures')}, 'prior_dataset_comparison': prior_checks,
                      'forecasts': {key: {'selected': value['selected_candidate'], 'test': value['test']['horizons']}
                                    for key, value in reports.items() if key != 'tuition'},
                      'output_dir': str(RUN)}, ensure_ascii=True, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, default=RUN)
    parser.add_argument('--observation-end', type=date.fromisoformat, default=CUTOFF)
    args = parser.parse_args()
    RUN, CUTOFF = args.run_dir.resolve(), args.observation_end
    main()
