"""Known import annotations are presentation-only; authentic business text stays."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.customer_text import course_description, session_note


class CustomerTextTests(unittest.TestCase):
    def test_known_course_annotations_are_omitted(self):
        self.assertEqual(course_description('Học phí gốc theo chu kỳ của HoaDon_HocPhi; lịch lấy từ DanhSachLop_LichHoc.'), '')
        self.assertEqual(course_description('Nhóm các cấp độ cùng tiền tố trong dữ liệu trung tâm cung cấp.'), '')

    def test_real_course_description_is_kept(self):
        value = 'Luyện giao tiếp với nguồn học liệu tiếng Anh phù hợp.'
        self.assertEqual(course_description(value), value)
        self.assertEqual(course_description(None), '')

    def test_session_import_prefix_only_is_removed(self):
        self.assertEqual(session_note('Nguồn BH00001'), '')
        self.assertEqual(session_note('Nguồn BH00002; Ôn tập Unit 3'), 'Ôn tập Unit 3')
        self.assertEqual(session_note('Nguồn BH00003; Hủy do mưa; học bù thứ bảy'), 'Hủy do mưa; học bù thứ bảy')

    def test_ordinary_teaching_and_cancellation_notes_are_kept(self):
        for value in ('Ôn tập Unit 3', 'Trung tâm hủy do mưa', 'Nguồn học: sách bài 2; ôn nghe', 'Nguồn BH là tài liệu tham khảo'):
            self.assertEqual(session_note(value), value)


if __name__ == '__main__':
    unittest.main()
