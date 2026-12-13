import { useState } from 'react'
import { Btn, CheckRow, Dialog, Notice, RadioChips, TextAreaField } from '../../../../common/ui'
import { CANCEL_REASONS, dayInfo, lastWord, parseIso } from './data'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


// Figma 11.3 / 11.2 (bản 2) — Hủy lớp học
export default function CancelClassModal({ cls, onConfirm, onClose }) {
  const { t: uiT } = useUiLanguage()

  const [reason, setReason] = useState(CANCEL_REASONS[0])
  const [note, setNote] = useState('')
  const [notify, setNotify] = useState(true)
  const [makeup, setMakeup] = useState(false)
  const [saving, setSaving] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')
  const day = dayInfo(parseIso(cls.iso))

  return (
    <Dialog title={uiT("Hủy lớp học")} tone="plain" onClose={onClose}>
      <div className="cm-fields">
        <div className="cm-info">
          <strong>{cls.name}</strong>
          <span>{uiT(day.long)}, {day.date}/{cls.iso.slice(0, 4)} · {cls.time ?? cls.slot.replace('-', '–')} · {cls.room}</span>
          <span>{uiT('Giảng viên')} {cls.teacher} · {cls.students}{' '}{uiT("học viên")}</span>
        </div>
        <RadioChips label={uiT("Lý do hủy lớp")} cols={1} value={reason} onChange={setReason} options={CANCEL_REASONS.map((r) => ({ value: r, label: r, danger: true }))} />
        <TextAreaField
          label={uiT("Ghi chú gửi học viên & phụ huynh")}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder={uiT("Cô {0} bận việc đột xuất, lớp sẽ được xếp học bù...", undefined, { "0": lastWord(cls.teacher) })}
        />
        <CheckRow checked={notify} onChange={setNotify} tone="danger">{uiT("Gửi thông báo cho")}{' '}{cls.students}{' '}{uiT("học viên & phụ huynh")}</CheckRow>
        <CheckRow checked={makeup} onChange={setMakeup} tone="danger">{uiT("Tạo buổi học bù (chọn lịch sau)")}</CheckRow>
        {errorMsg && (
          <Notice tone="red" title={uiT("Không thể hủy buổi học")}>
            <p role="alert" style={{ margin: 0 }}>{uiT(errorMsg)}</p>
          </Notice>
        )}
      </div>
      <div className="u-modal__foot">
        <Btn variant="ghost" disabled={saving} onClick={onClose}>{uiT("Giữ lớp")}</Btn>
        <Btn variant="danger" disabled={saving} onClick={async () => {
          setSaving(true)
          setErrorMsg('')
          try { await onConfirm({ reason, note, notify, makeup }) }
          catch (error) { setErrorMsg(error.message || 'Không thể hủy buổi học. Vui lòng thử lại.') }
          finally { setSaving(false) }
        }}>{saving ? uiT("Đang xử lý…") : uiT("Xác nhận hủy")}</Btn>
      </div>
    </Dialog>
  )
}
