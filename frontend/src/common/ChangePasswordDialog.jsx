import { useRef, useState } from 'react'
import { Btn, Dialog, PasswordField } from './ui'
import { changePassword } from '../api/auth'
import { passwordError, passwordStrength } from './passwordValidation'
import { useLanguage as useUiLanguage } from "../i18n/LanguageContext";


export default function ChangePasswordDialog({ onClose, notify, onChangePassword = changePassword }) {
  const { t: uiT } = useUiLanguage()

  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const pending = useRef(false)
  const strength = passwordStrength(next)
  const close = () => { if (!pending.current) onClose() }
  async function submit(event) {
    event.preventDefault()
    if (pending.current) return
    const problem = passwordError(current, next, confirm)
    setError(problem)
    if (problem) return
    pending.current = true; setSaving(true)
    try {
      await onChangePassword({ currentPassword: current, newPassword: next })
      notify?.('Đã đổi mật khẩu. Bạn vẫn đăng nhập trên trình duyệt này; các phiên cũ đã hết hiệu lực.')
      onClose()
    } catch (failure) {
      setError(failure.response?.data?.message || failure.message || 'Chưa đổi được mật khẩu. Vui lòng thử lại.')
    } finally { pending.current = false; setSaving(false) }
  }
  return <Dialog title={uiT("Đổi mật khẩu")} subtitle={uiT("Giữ đăng nhập trên trình duyệt này và đăng xuất các phiên khác.")} size="sm" onClose={close}>
    <form onSubmit={submit} noValidate>
      <fieldset disabled={saving} style={{ border: 0, padding: 0, margin: 0, display: 'grid', gap: 16 }}>
        <PasswordField label={uiT("Mật khẩu hiện tại")} required value={current} autoComplete="current-password" onChange={event => setCurrent(event.target.value)} />
        <PasswordField label={uiT("Mật khẩu mới")} required value={next} autoComplete="new-password" placeholder={uiT("Tối thiểu 8 ký tự, tối đa 72 byte")} onChange={event => setNext(event.target.value)} />
        {next && <div aria-live="polite" style={{ color: strength.color, fontSize: 13 }}>
          <div style={{ height: 4, background: '#dbe5e9', borderRadius: 4, marginBottom: 6 }}><div style={{ height: '100%', width: `${strength.score * 25}%`, background: strength.color, borderRadius: 4 }} /></div>{uiT("Độ mạnh:")}{' '}{uiT(strength.label)}
        </div>}
        <PasswordField label={uiT("Xác nhận mật khẩu mới")} required value={confirm} autoComplete="new-password" onChange={event => setConfirm(event.target.value)} />
        {confirm && <p role="status" style={{ margin: 0, fontSize: 13, color: confirm === next ? '#21755c' : '#a13e36' }}>{confirm === next ? uiT("Mật khẩu xác nhận đã khớp") : uiT("Mật khẩu xác nhận chưa khớp")}</p>}
        {error && <p role="alert" style={{ color: '#a13e36', margin: 0 }}>{uiT(error)}</p>}
      </fieldset>
      <div className="u-modal__foot"><Btn variant="ghost" disabled={saving} onClick={close}>{uiT("Hủy")}</Btn><Btn type="submit" disabled={saving}>{saving ? uiT("Đang lưu…") : uiT("Đổi mật khẩu")}</Btn></div>
    </form>
  </Dialog>
}
