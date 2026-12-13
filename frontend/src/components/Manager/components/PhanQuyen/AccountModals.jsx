import { useState } from 'react'
import { Lock, Mail, User } from 'lucide-react'
import { Btn, CheckRow, Chip, Dialog, FormModal, Notice, RadioChips, SelectField } from '../../../../common/ui'
import { TEACHING, lecturerStore } from '../GiangVien/data'
import { LOCK_REASONS, ROLES } from './data'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


const classesOf = (account) => {
  const lecturer = lecturerStore.get().find((item) => item.name === account.name)
  if (!lecturer) return 0
  return (TEACHING[lecturer.id] ?? []).length
}

// Thêm / sửa tài khoản (Figma không có màn riêng cho form này — dùng chung kiểu form với các modal khác)
export function AccountFormModal({ account, onSubmit, onClose }) {
  const { t: uiT } = useUiLanguage()

  const editing = Boolean(account)
  return (
    <FormModal
      title={editing ? uiT("Sửa tài khoản") : uiT("Thêm tài khoản")}
      subtitle={editing ? account.email : uiT("Tạo tài khoản đăng nhập mới cho hệ thống")}
      fields={[
        { name: 'name', label: 'Họ và tên', icon: User, placeholder: 'Nguyễn Văn A', required: true },
        { name: 'email', label: 'Email đăng nhập', icon: Mail, placeholder: 'email@neko.edu.vn', required: true },
        { name: 'role', label: 'Vai trò', type: 'select', icon: User, options: ROLES },
        { name: 'password', label: editing ? 'Mật khẩu mới' : 'Mật khẩu tạm thời', type: 'password', icon: Lock, placeholder: editing ? 'Để trống nếu không đổi' : 'Tối thiểu 8 ký tự', required: !editing },
      ]}
      initial={editing ? { name: account.name, email: account.email, role: account.role } : { role: ROLES[1] }}
      submitLabel={editing ? uiT("Lưu thay đổi") : uiT("Tạo tài khoản")}
      cancelVariant="ghost"
      onSubmit={onSubmit}
      onClose={onClose}
    />
  )
}

// Figma 18.3 — Tạm khóa tài khoản
export function LockModal({ account, onConfirm, onClose }) {
  const { t: uiT } = useUiLanguage()

  const [reason, setReason] = useState(LOCK_REASONS[0])
  const [period, setPeriod] = useState('forever')
  const [logout, setLogout] = useState(true)
  const [mail, setMail] = useState(true)
  const classCount = classesOf(account)
  return (
    <Dialog title={uiT("Tạm khóa tài khoản")} subtitle={uiT("Người dùng không thể đăng nhập cho đến khi bạn mở khóa")} onClose={onClose}>
      <div className="cm-fields">
        <div className="u-field">
          <span className="u-field__label">{uiT("Tài khoản")}</span>
          <div className="u-control"><User size={16} /><span style={{ color: 'var(--text)' }}>{account.name} · {account.email} · {uiT(account.role)}</span></div>
        </div>
        <SelectField label={uiT("Lý do tạm khóa")} options={LOCK_REASONS} value={reason} onChange={(e) => setReason(e.target.value)} />
        <RadioChips label={uiT("Thời gian tạm khóa")} cols={3} value={period} onChange={setPeriod} options={[{ value: 'forever', label: 'Đến khi mở lại' }, { value: '7', label: '7 ngày' }, { value: '30', label: '30 ngày' }]} />
        <CheckRow checked={logout} onChange={setLogout}>{uiT("Đăng xuất khỏi mọi thiết bị ngay")}</CheckRow>
        <CheckRow checked={mail} onChange={setMail}>{uiT("Gửi email thông báo cho người dùng")}</CheckRow>
        {classCount > 0 && <Notice tone="amber">{uiT("Giảng viên đang phụ trách")}{' '}{classCount}{' '}{uiT("lớp. Lịch và dữ liệu được giữ nguyên; hãy phân công giảng viên khác phụ trách nếu cần.")}</Notice>}
      </div>
      <div className="u-modal__foot">
        <Btn variant="ghost" size="sq" onClick={onClose}>{uiT("Hủy")}</Btn>
        <Btn size="sq" onClick={() => onConfirm({ reason, period, logout, mail })}>{uiT("Tạm khóa")}</Btn>
      </div>
    </Dialog>
  )
}

// Figma 18.4 — Xóa tài khoản (phải gõ "XÓA" để xác nhận)
export function DeleteModal({ account, onConfirm, onClose }) {
  const { t: uiT } = useUiLanguage()

  const [text, setText] = useState('')
  const classCount = classesOf(account)
  return (
    <Dialog title={uiT("Xóa tài khoản")} subtitle={uiT("Xóa vĩnh viễn tài khoản khỏi hệ thống")} onClose={onClose}>
      <Notice tone="red" title={uiT("Xóa tài khoản không thể hoàn tác")} className="cm-fields">{uiT("Người dùng sẽ mất quyền đăng nhập vĩnh viễn.")}</Notice>
      <div className="pq-sum" style={{ marginTop: 14 }}>
        <div><div><strong>{account.name} · {uiT(account.role)}</strong><small>{account.email}</small></div></div>
        {classCount > 0 && <div><div><strong>{uiT("Lớp đang phụ trách")}</strong><small>{classCount}{' '}{uiT("lớp — cần phân công lại trước khi xóa")}</small></div><Chip tone="red">{uiT("Cần xử lý")}</Chip></div>}
        <div><div><strong>{uiT("Điểm danh và bảng điểm")}</strong><small>{uiT("Được giữ lại, hiển thị ẩn danh")}</small></div><Chip tone="green">{uiT("Giữ lại")}</Chip></div>
      </div>
      <label className="u-field__label" htmlFor="confirm-delete">{uiT("Nhập XÓA để xác nhận")}</label>
      <input id="confirm-delete" className="pq-confirm" style={{ marginTop: 6 }} value={text} onChange={(e) => setText(e.target.value)} autoComplete="off" />
      <div className="u-modal__foot">
        <Btn variant="ghost" size="sq" onClick={onClose}>{uiT("Hủy")}</Btn>
        <Btn variant="danger" size="sq" disabled={text.trim().toUpperCase() !== 'XÓA'} onClick={onConfirm}>{uiT("Xóa tài khoản")}</Btn>
      </div>
    </Dialog>
  )
}
