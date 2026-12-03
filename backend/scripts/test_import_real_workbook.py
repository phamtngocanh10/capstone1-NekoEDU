"""Critical replacement guards; reads the local source, never connects to SQL."""
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
import unittest

from scripts.import_real_workbook import (
    AS_OF, SOURCE_SHA, ImportErrorSafe, load_source, schedule_parts, source_course_grouping, validate,
)


SOURCE = Path(r"C:\Users\ACER\Downloads\Nekoedudulieu.xlsx")


@unittest.skipUnless(SOURCE.is_file(), "Provider workbook is intentionally not committed")
class WorkbookReplacementGuards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.digest, cls.tables, cls.records = load_source(SOURCE)

    def changed(self, sheet, row, column, value):
        tables = deepcopy(self.tables)
        values = list(tables[sheet][row])
        values[column] = value
        tables[sheet][row] = tuple(values)
        return tables

    def test_attested_source_balances_and_preserves_pending_funds(self):
        self.assertEqual(self.digest, SOURCE_SHA)
        result = validate(self.tables)
        self.assertEqual(result["payment_total"], 985500000)
        self.assertEqual(result["pending_reconciliation_count"], 25)
        self.assertEqual(result["ledger_matches_observed_months"], 3)
        self.assertEqual(len(self.records), 9477)

    def test_payment_for_wrong_student_is_rejected(self):
        source = self.tables["ThanhToan"][0]
        other = next(r[0] for r in self.tables["DanhSachHocSinh"] if r[0] != source[9])
        with self.assertRaisesRegex(ImportErrorSafe, "relationship"):
            validate(self.changed("ThanhToan", 0, 9, other))

    def test_invoice_overpayment_is_rejected(self):
        with self.assertRaisesRegex(ImportErrorSafe, "overpayment"):
            validate(self.changed("ThanhToan", 0, 4, 100000000))

    def test_payment_after_confirmed_cutoff_is_rejected(self):
        with self.assertRaisesRegex(ImportErrorSafe, "relationship/date"):
            validate(self.changed("ThanhToan", 0, 3, AS_OF + timedelta(days=1)))

    def test_invalid_contact_is_rejected_without_placeholder(self):
        with self.assertRaisesRegex(ImportErrorSafe, "phone"):
            validate(self.changed("DanhSachHocSinh", 0, 7, "unknown"))

    def test_malformed_timetable_is_rejected(self):
        with self.assertRaisesRegex(ImportErrorSafe, "schedule"):
            validate(self.changed("DanhSachLop_LichHoc", 0, 4, "Chưa có lịch"))

    def test_weekend_and_weekday_source_schedules_keep_duration(self):
        weekend = schedule_parts("Thứ 7 - CN (08:30 - 10:00)")
        weekdays = schedule_parts("Thứ 2 - Thứ 4 (19:15 - 20:45)")
        self.assertEqual(weekend[0], [6, 7])
        self.assertEqual(weekdays[0], [1, 3])
        self.assertEqual(weekend[3], 90)
        self.assertEqual(weekdays[3], 90)

    def test_catalog_groups_and_curriculum_numbers_come_from_actual_labels(self):
        groups, assignments = source_course_grouping(self.tables)
        self.assertEqual(groups, ["KINDY", "KID", "TEEN"])
        self.assertEqual(len(assignments), 8)
        self.assertEqual(assignments["KH-KINDY-2026"], ("KINDY", None))
        self.assertEqual(assignments["KH-KID1-2026"], ("KID", 1))
        self.assertEqual(assignments["KH-TEEN3-2026"], ("TEEN", 3))


if __name__ == "__main__":
    unittest.main()
