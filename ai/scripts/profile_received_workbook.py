"""Profile the user-provided workbook without exposing names/contact information."""
from __future__ import annotations

from collections import Counter, defaultdict
import argparse
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import shutil

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path('C:/Users/ACER/Downloads/Nekoedudulieu.xlsx')
RUN = ROOT / 'runs' / 'workbook-20261126-e88542c3'


def day(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if value in (None, ''):
        return None
    for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%Y-%m-%d %H:%M:%S'):
        try:
            return datetime.strptime(str(value), fmt).date()
        except ValueError:
            pass
    raise ValueError(f'Unrecognized date format: {value!r}')


def numeric(value):
    if value in (None, ''):
        return None
    return float(value)


def sheet_rows(book, name, header_row):
    rows = list(book[name].iter_rows(values_only=True))
    headers = [str(value or '').strip() for value in rows[header_row - 1]]
    return [dict(zip(headers, row)) for row in rows[header_row:] if any(value is not None for value in row)]


def profile():
    RUN.mkdir(parents=True, exist_ok=True)
    received = ROOT / '.local-backups' / 'received' / '20261126'
    received.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SOURCE, received / SOURCE.name)
    book = load_workbook(SOURCE, read_only=True, data_only=True)
    raw = load_workbook(SOURCE, read_only=True, data_only=False)
    sheets = {}
    for sheet in book:
        formula_count = sum(isinstance(cell, str) and cell.startswith('=')
                            for row in raw[sheet.title].iter_rows(values_only=True) for cell in row)
        sheets[sheet.title] = {'rows_including_headers': sheet.max_row, 'columns': sheet.max_column,
                               'formulas': formula_count}
    students = sheet_rows(book, 'DanhSachHocSinh', 2)
    original_tuition = sheet_rows(book, 'TheoDoiHocPhi', 3)
    enrollments = sheet_rows(book, 'GhiDanh_ChiTiet', 1)
    invoices = sheet_rows(book, 'HoaDon_HocPhi', 1)
    payments = sheet_rows(book, 'ThanhToan', 1)
    sessions = sheet_rows(book, 'BuoiHoc_Lich', 1)
    attendance = sheet_rows(book, 'DiemDanh', 1)
    scores = sheet_rows(book, 'KetQua_KiemTra', 1)
    changes = sheet_rows(book, 'LichSu_TrangThai', 1)
    ledger = sheet_rows(book, 'ThuChi_ChuanHoa', 1)
    finance = [row for row in sheet_rows(book, 'BangThuChi_09_2025_09_2026', 3)
               if isinstance(row['Tháng/Năm'], str) and len(row['Tháng/Năm']) == 7]
    student_map = {row['Mã học sinh']: row for row in students}
    invoice_map = {row['Mã hóa đơn']: row for row in invoices}
    session_map = {row['Mã buổi học']: row for row in sessions}
    enroll_map = {row['Mã học viên']: row for row in enrollments}

    def duplicates(rows, key):
        return len(rows) - len({row[key] for row in rows})

    checks = {
        'duplicate_student_ids': duplicates(students, 'Mã học sinh'),
        'duplicate_enrollment_ids': duplicates(enrollments, 'Mã ghi danh'),
        'duplicate_invoice_ids': duplicates(invoices, 'Mã hóa đơn'),
        'duplicate_payment_ids': duplicates(payments, 'Mã giao dịch'),
        'duplicate_session_ids': duplicates(sessions, 'Mã buổi học'),
        'duplicate_student_session_pairs': len(attendance) - len({(row['Mã học viên'], row['Mã buổi học']) for row in attendance}),
        'payments_without_invoice': sum(row['Mã hóa đơn'] not in invoice_map for row in payments),
        'invoices_without_student': sum(row['Mã học viên'] not in student_map for row in invoices),
        'attendance_without_session': sum(row['Mã buổi học'] not in session_map for row in attendance),
        'attendance_without_student': sum(row['Mã học viên'] not in student_map for row in attendance),
        'due_before_issue': sum(day(row['Hạn đóng']) < day(row['Ngày lập']) for row in invoices),
        'invoice_before_student_start': sum(day(row['Ngày lập']) < day(student_map[row['Mã học viên']]['Thời gian vào học']) for row in invoices),
        'payment_before_invoice_issue': sum(day(row['Ngày thanh toán']) < day(invoice_map[row['Mã hóa đơn']]['Ngày lập']) for row in payments),
        'payment_student_disagrees_with_invoice': sum(row['Mã học viên'] != invoice_map[row['Mã hóa đơn']]['Mã học viên'] for row in payments),
        'attendance_date_disagrees_with_session': sum(day(row['Ngày buổi học']) != day(session_map[row['Mã buổi học']]['Ngày buổi học']) for row in attendance),
        'attendance_class_disagrees_with_session': sum(row['Mã lớp'] != session_map[row['Mã buổi học']]['Mã lớp'] for row in attendance),
        'attendance_before_student_start': sum(day(row['Ngày buổi học']) < day(student_map[row['Mã học viên']]['Thời gian vào học']) for row in attendance),
        'score_outside_scale': sum(not 0 <= numeric(row['Điểm đạt']) <= numeric(row['Điểm tối đa']) for row in scores),
        'score_published_before_exam': sum(day(row['Ngày công bố']) < day(row['Ngày kiểm tra']) for row in scores),
        'invoice_amount_reconciliation_failures': sum(abs(numeric(row['Học phí gốc']) - numeric(row['Giảm anh chị em']) - numeric(row['Giảm trừ khác']) - numeric(row['Số tiền phải thu'])) > 1 for row in invoices),
    }
    pay_by_invoice = defaultdict(list)
    for row in payments:
        pay_by_invoice[row['Mã hóa đơn']].append(row)
    by_month = {}
    for month in sorted({row['Kỳ học phí (8 buổi)'] for row in invoices}):
        items = [row for row in invoices if row['Kỳ học phí (8 buổi)'] == month]
        overpaid, label_counts, disagreements, invoice_before_start = 0, Counter(), 0, 0
        for row in items:
            amount = numeric(row['Số tiền phải thu'])
            due = day(row['Hạn đóng'])
            before = sum(numeric(payment['Số tiền trả/hoàn']) * (-1 if 'hoàn' in payment['Loại giao dịch'].lower() else 1)
                         for payment in pay_by_invoice[row['Mã hóa đơn']]
                         if (day(payment['Ngày thanh toán']) - due).days <= 14)
            paid_all = sum(numeric(payment['Số tiền trả/hoàn']) * (-1 if 'hoàn' in payment['Loại giao dịch'].lower() else 1)
                           for payment in pay_by_invoice[row['Mã hóa đơn']])
            label = int(amount - before > 1)
            label_counts[label] += 1
            overpaid += paid_all > amount + 1
            overdue_recorded = 'quá hạn' in row['Trạng thái học phí'].lower()
            disagreements += label != int(overdue_recorded)
            invoice_before_start += day(row['Ngày lập']) < day(student_map[row['Mã học viên']]['Thời gian vào học'])
        by_month[month] = {'invoices': len(items), 'late_due_plus_14': label_counts[1],
                           'paid_by_due_plus_14': label_counts[0], 'overpaid_invoices': overpaid,
                           'disagreements_with_recorded_overdue_status': disagreements,
                           'invoice_before_student_start': invoice_before_start}
    levels = Counter(row['Level'] for row in students)
    status_dist = {str(month): dict(Counter(row[f'Tháng {month} - Trạng thái'] for row in original_tuition)) for month in (7, 8, 9)}
    dates = {
        'student_start': sorted(day(row['Thời gian vào học']).isoformat() for row in students),
        'attendance': sorted(day(row['Ngày buổi học']).isoformat() for row in attendance),
        'scores_published': sorted(day(row['Ngày công bố']).isoformat() for row in scores),
        'payments': sorted(day(row['Ngày thanh toán']).isoformat() for row in payments),
        'status_changes': sorted(day(row['Ngày có hiệu lực']).isoformat() for row in changes),
    }
    date_ranges = {key: {'first': values[0], 'last': values[-1]} for key, values in dates.items() if values}
    finance_export = [{'month': row['Tháng/Năm'][3:] + '-' + row['Tháng/Năm'][:2],
                       'revenue': numeric(row['Thực thu học phí (VNĐ)']),
                       'expenses': numeric(row['Tổng chi phí (VNĐ)']),
                       'students': numeric(row['Số HS đang học'])} for row in finance]
    finance_export.sort(key=lambda row: row['month'])
    ledger_checks = []
    for month in ('2026-07', '2026-08', '2026-09'):
        source_row = next(row for row in finance_export if row['month'] == month)
        sums = {'revenue': 0., 'expenses': 0.}
        for row in ledger:
            if day(row['Ngày phát sinh']).strftime('%Y-%m') == month:
                sums['revenue' if row['Loại Thu/Chi'] == 'Thu' else 'expenses'] += numeric(row['Số tiền'])
        ledger_checks.append({'month': month, 'monthly_summary': {key: source_row[key] for key in sums},
                              'ledger': sums, 'difference': {key: sums[key] - source_row[key] for key in sums}})
    source_labels = {}
    for name in ('GhiDanh_ChiTiet', 'HoaDon_HocPhi', 'BuoiHoc_Lich', 'LichSu_TrangThai'):
        rows = {'GhiDanh_ChiTiet': enrollments, 'HoaDon_HocPhi': invoices, 'BuoiHoc_Lich': sessions,
                'LichSu_TrangThai': changes}[name]
        source_labels[name] = dict(Counter(row.get('Nguồn dữ liệu') or '(blank)' for row in rows))
    counts = {'students': len(students), 'original_tuition_rows': len(original_tuition), 'enrollments': len(enrollments),
              'invoices': len(invoices), 'payments': len(payments), 'sessions': len(sessions),
              'attendance': len(attendance), 'score_rows': len(scores), 'status_changes': len(changes),
              'finance_months': len(finance), 'ledger_rows': len(ledger)}
    result = {'source_file': SOURCE.name, 'sha256': hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
              'user_attestation': {'date': '2026-11-26', 'kind': 'actual_center_data_per_user',
                 'clarification': 'User explicitly corrected workbook simulation annotations as labeling mistakes. Original workbook retained unchanged.',
                 'independent_document_verification': False},
              'sheets': sheets, 'counts': counts, 'checks': checks, 'date_ranges': date_ranges,
              'invoice_labels_by_month': by_month, 'original_payment_statuses': status_dist,
              'levels': dict(levels), 'enrollment_statuses': dict(Counter(row['Trạng thái hiện tại'] for row in enrollments)),
              'history_statuses': dict(Counter(row['Trạng thái'] for row in changes)),
              'source_annotation_counts': source_labels, 'finance_monthly': finance_export,
              'ledger_reconciliation': ledger_checks}
    (RUN / 'profile.json').write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str) + '\n', encoding='utf-8')
    # Intermediate analysis is kept out of Git and the public report; no names/contacts retained.
    data = {'students': [{'student_id': row['Mã học sinh'], 'start_date': day(row['Thời gian vào học']).isoformat(),
                          'level': row['Level'], 'class_name': row['Lớp học']} for row in students],
            'tuition_original': original_tuition, 'enrollments': enrollments, 'invoices': invoices, 'payments': payments,
            'sessions': sessions, 'attendance': attendance, 'scores': scores, 'history': changes,
            'finance_monthly': finance_export}
    # Original tuition carries names: retain only model columns for intermediate use.
    personal = {'Họ và tên', 'Tên tiếng Anh'}
    data['tuition_original'] = [{key: value for key, value in row.items() if key not in personal} for row in original_tuition]
    (RUN / 'normalized_source.json').write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str) + '\n', encoding='utf-8')
    book.close()
    raw.close()
    print(json.dumps({key: result[key] for key in ('counts', 'checks', 'date_ranges', 'invoice_labels_by_month', 'enrollment_statuses', 'history_statuses', 'ledger_reconciliation')}, ensure_ascii=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=SOURCE)
    parser.add_argument('--output-dir', type=Path, default=RUN)
    args = parser.parse_args()
    SOURCE, RUN = args.source.resolve(), args.output_dir.resolve()
    profile()
