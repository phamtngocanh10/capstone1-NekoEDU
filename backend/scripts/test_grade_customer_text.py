"""No database access: grade comments retain teaching text, hide import audit."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.grade_customer_text import clean_grade_comment, clean_grade_title


class GradeCustomerTextTests(unittest.TestCase):
    def test_original_outcome_and_comment_retained(self):
        self.assertEqual(clean_grade_comment(
            "Đạt; Cần luyện phát âm; nguồn KQ0001; nhập Excel, không có người ghi gốc"
        ), "Đạt; Cần luyện phát âm")

    def test_does_not_infer_an_outcome_from_score_or_missing_comment(self):
        self.assertEqual(clean_grade_comment(None), "")
        self.assertEqual(clean_grade_comment("0"), "0")
        self.assertEqual(clean_grade_comment("Chưa đạt"), "Chưa đạt")

    def test_teaching_feedback_is_not_truncated(self):
        for comment in [
            "Cần đọc thêm nguồn tài liệu đã gửi; làm bài đầy đủ.",
            "Nguồn luyện nghe: bài 3; nhận xét tốt.",
            "Đạt; nguồn học bổ sung là sách đọc; cần ôn tập.",
            "Đạt; nguồn KQ0001; ghi nhận bởi giảng viên",
            "Đạt; nguồn KQ0001; nhập Excel, không có người ghi gốc; luyện thêm",
        ]:
            with self.subTest(comment=comment):
                self.assertEqual(clean_grade_comment(comment), comment)

    def test_marker_only_and_accidental_case_or_spacing(self):
        self.assertEqual(clean_grade_comment("; nguồn KQ01; nhập Excel, không có người ghi gốc"), "")
        self.assertEqual(clean_grade_comment(" Chưa đạt; NGUỒN KQ01; NHẬP EXCEL, KHÔNG CÓ NGƯỜI GHI GỐC  "), "Chưa đạt")

    def test_only_confirmed_mistaken_title_annotation_is_removed(self):
        self.assertEqual(clean_grade_title("Kiểm tra tháng 9 (mô phỏng) — Phonics"), "Kiểm tra tháng 9 — Phonics")
        self.assertEqual(clean_grade_title("Kiểm tra (lần 2) — Vocabulary"), "Kiểm tra (lần 2) — Vocabulary")


if __name__ == "__main__":
    unittest.main()
