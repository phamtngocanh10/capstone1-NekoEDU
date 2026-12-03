"""Keep business descriptions while omitting known import bookkeeping text."""
import re

_IMPORT_DESCRIPTIONS = {
    'Học phí gốc theo chu kỳ của HoaDon_HocPhi; lịch lấy từ DanhSachLop_LichHoc.',
    'Nhóm các cấp độ cùng tiền tố trong dữ liệu trung tâm cung cấp.',
}
_SESSION_PREFIX = re.compile(r'^Nguồn\s+BH\d+(?:\s*;\s*|\s*$)', re.IGNORECASE)


def course_description(value):
    text = str(value or '').strip()
    return '' if text in _IMPORT_DESCRIPTIONS else text


def session_note(value):
    return _SESSION_PREFIX.sub('', str(value or '').strip(), count=1).strip()
