import { BookOpen, Calendar, MapPin, CirclePlus, UserCheck, Users } from 'lucide-react'
import { FormModal } from '../../../../common/ui'
import { academicStore, TIME_SLOTS } from './data'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


// Figma 10.3 — Tạo lớp học mới (Figma có 2 ô "Phòng học" trùng nhau, ở đây chỉ giữ một).
export default function ClassFormModal({ course, onSubmit, onClose }) {
  const { t: uiT } = useUiLanguage()

  const { catalog } = academicStore.use()
  const fields = [
  { name: 'course', label: 'Khóa học', type: 'select', icon: BookOpen, options: catalog.courses.map((c) => ({ value: String(c.id), label: c.name, translate: false })), placeholder: 'Chọn khóa học', required: true },
  { name: 'teacher', label: 'Giảng viên phụ trách', type: 'select', icon: UserCheck, options: catalog.staff.filter((item) => item.position === 'LECTURER').map((item) => ({ value: String(item.id), label: item.name, translate: false })), placeholder: 'Chọn giảng viên', required: true },
  { name: 'name', label: 'Tên lớp học', icon: BookOpen, placeholder: 'VD: KINDY 1C hoặc KID 2C', required: true, full: true },
  { name: 'room', label: 'Phòng học', type: 'select', icon: MapPin, options: catalog.rooms.map((item) => item.code), placeholder: 'Chọn phòng học', required: true },
  { name: 'cap', label: 'Sĩ số tối đa', type: 'number', icon: Users, placeholder: '20', required: true },
  { name: 'days', label: 'Lịch học trong tuần', type: 'days', required: true },
  { name: 'slot', label: 'Khung giờ', type: 'select', icon: Calendar, options: TIME_SLOTS, placeholder: 'Chọn khung giờ', required: true },
  { name: 'start', label: 'Ngày khai giảng', type: 'date', required: true },
]


  return (
    <FormModal
      title={uiT("Tạo lớp học mới")}
      subtitle={uiT("Mở lớp mới thuộc một khóa học đã có sẵn")}
      fields={fields}
      initial={{ course: String(catalog.courses.find((item) => item.groupId === course?.id)?.id ?? catalog.courses[0]?.id ?? ''), cap: 20, days: ['T2', 'T4', 'T6'], slot: TIME_SLOTS[4] }}
      submitLabel={uiT("Tạo lớp")}
      submitIcon={CirclePlus}
      onSubmit={onSubmit}
      onClose={onClose}
    />
  )
}
