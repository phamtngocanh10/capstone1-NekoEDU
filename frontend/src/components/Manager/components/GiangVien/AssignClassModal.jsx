import { useState } from 'react'
import { BookOpen, Calendar } from 'lucide-react'
import { Btn, DayToggles, Dialog, RadioChips, SelectField, TextField } from '../../../../common/ui'
import { ASSIGNABLE, ASSIGN_SLOTS, TEACHING } from './data'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


function hoursOf(slot) {
  const [start, end] = slot.split(' – ').map((time) => { const [hour, minute] = time.split(':').map(Number); return hour + minute / 60 })
  return end - start
}

function slotLabel(slot) {
  const hour = parseInt(slot, 10)
  let period = 'Tối'
  if (hour < 12) period = 'Sáng'
  else if (hour < 17) period = 'Chiều'
  return `${slot} · ${period}`
}

// Figma 12.5 — Phân công lớp học cho giảng viên, có kiểm tra trùng lịch & tổng giờ dạy.
export default function AssignClassModal({ lecturer, onSubmit, onClose }) {
  const { t: uiT } = useUiLanguage()

  const [cls, setCls] = useState(ASSIGNABLE[0]?.value ?? '')
  const [role, setRole] = useState(lecturer.role)
  const [start, setStart] = useState(() => { const first = ASSIGNABLE[0]?.start; const iso = first?.split('/').reverse().join('-'); return iso && iso > new Date().toISOString().slice(0, 10) ? first : new Date().toLocaleDateString('vi-VN') })
  const [days, setDays] = useState(ASSIGNABLE[0]?.days ?? [])
  const [slot, setSlot] = useState(ASSIGNABLE[0]?.slot ?? ASSIGN_SLOTS[2])
  const meta = ASSIGNABLE.find((c) => c.value === cls) ?? { room: '—' }

  const pickClass = (value) => {
    const classInfo = ASSIGNABLE.find((classItem) => classItem.value === value)
    setCls(value)
    const startDate = classInfo?.start?.split('/').reverse().join('-')
    if (startDate && startDate > new Date().toISOString().slice(0, 10)) setStart(classInfo.start)
    setDays(classInfo?.days ?? [])
    setSlot(classInfo?.slot ?? ASSIGN_SLOTS[0])
  }

  const timeLabel = slot.replace(' – ', '–')
  const teachingClasses = TEACHING[lecturer.id] ?? []
  const conflicts = teachingClasses
    .filter((classItem) => classItem.name !== cls.split(' · ')[0] && classItem.days && classItem.slot === slot)
    .map((classItem) => ({
      name: classItem.name,
      days: classItem.days.filter((day) => days.includes(day)),
    }))
    .filter((classItem) => classItem.days.length > 0)
  const total = lecturer.hours + days.length * hoursOf(slot)

  const blocked = conflicts.length > 0 || days.length === 0 || !cls

  return (
    <Dialog title={uiT("Phân công lớp học")} subtitle={uiT("Giảng viên: {0} · hiện dạy {1} lớp, {2} giờ / tuần", undefined, { "0": lecturer.name, "1": (TEACHING[lecturer.id] ?? []).length, "2": lecturer.hours })} onClose={onClose}>
      <div className="u-form">
        <SelectField label={uiT("Lớp học")} icon={BookOpen} full options={ASSIGNABLE.map((c) => c.value)} value={cls} onChange={(e) => pickClass(e.target.value)} />
        <RadioChips label={uiT("Vai trò")} cols={2} value={role} onChange={setRole} options={[{ value: 'lecturer', label: 'Giảng viên' }, { value: 'assistant', label: 'Trợ giảng' }]} />
        <TextField label={uiT("Ngày bắt đầu")} icon={Calendar} value={start} onChange={(e) => setStart(e.target.value)} />
        <DayToggles label={uiT("Lịch dạy trong tuần")} shape="box" value={days} onChange={setDays} />
        <SelectField label={uiT("Khung giờ")} icon={Calendar} full options={[...new Set([...ASSIGN_SLOTS, ...ASSIGNABLE.map((item) => item.slot)])].map((slot) => ({ value: slot, label: slotLabel(slot) }))} value={slot} onChange={(e) => setSlot(e.target.value)} />
      </div>

      <div className="as-check">
        <h5>{uiT("Kiểm tra lịch & phòng")}</h5>
        <ul>
          <li className="is-ok"><i />{uiT("Phòng")}{' '}{meta.room}{' '}{uiT("còn trống khung")}{' '}{timeLabel}</li>
          {conflicts.map((classItem) => <li key={classItem.name} className="is-bad"><i />{uiT("Trùng lịch")}{' '}{classItem.days.map(day => uiT(day)).join(', ')} {timeLabel}{uiT(": đang dạy")}{' '}{classItem.name}</li>)}
          <li className="is-ok"><i />{uiT("Tổng giờ dạy sau phân công:")}{' '}{total}{' '}{uiT("giờ mỗi tuần")}</li>
          {conflicts.length > 0 && <li className="is-tip">{uiT("Chọn khung giờ khác để tránh trùng lịch")}{' '}{conflicts[0].days.map(day => uiT(day)).join(', ')} {timeLabel}</li>}
        </ul>
      </div>

      <div className="u-modal__foot">
        <Btn variant="ghost" size="sq" onClick={onClose}>{uiT("Hủy")}</Btn>
        <Btn size="sq" disabled={blocked} onClick={() => onSubmit({ cls, role, start, days, slot })}>{uiT("Phân công")}</Btn>
      </div>
    </Dialog>
  )
}
