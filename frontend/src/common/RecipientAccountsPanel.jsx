import { useState } from 'react'
import { Btn, Dialog } from './ui'
import { provisionRecipientAccounts } from '../api/recipientAccounts'
import { operationError } from '../api/finance'
import { credentialsCsv } from './recipientSelection'
import './recipientAccounts.css'
import { useLanguage as useUiLanguage } from "../i18n/LanguageContext";


export default function RecipientAccountsPanel({ students = [], studentIds = [], loading = false, onChanged }) {
  const { t: uiT } = useUiLanguage()

  const selected = students.filter((s) => studentIds.includes(s.studentId))
  const missing = selected.filter((s) => s.status === 'MISSING_ACCOUNT')
  const blocked = selected.filter((s) => !['READY', 'MISSING_ACCOUNT'].includes(s.status))
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [credentials, setCredentials] = useState([])
  const [downloaded, setDownloaded] = useState(false)
  async function provision() {
    setBusy(true); setError('')
    try {
      const data = await provisionRecipientAccounts(missing.map((s) => s.studentId))
      setCredentials(data.credentials ?? []); setDownloaded(false); setConfirming(false)
      await onChanged?.()
    } catch (err) { setError(operationError(err)) }
    finally { setBusy(false) }
  }
  function download() {
    const url = URL.createObjectURL(new Blob([credentialsCsv(credentials)], { type: 'text/csv;charset=utf-8' }))
    const anchor = document.createElement('a'); anchor.href = url
    anchor.download = 'Tai-khoan-hoc-vien.csv'; anchor.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000); setDownloaded(true)
  }
  return <div className="ra-panel" aria-busy={loading || busy}>
    {loading ? <p role="status">{uiT("Đang kiểm tra tài khoản nhận thông báo…")}</p> : <>
      <p><strong>{selected.filter((s) => s.status === 'READY').length}/{selected.length}</strong>{' '}{uiT("học viên đã có tài khoản nhận thông báo trong ứng dụng.")}</p>
      {missing.length > 0 && <><p>{missing.length}{' '}{uiT("học viên chưa có tài khoản. Cấp tài khoản để học viên/phụ huynh đăng nhập và nhận thông báo.")}</p><Btn size="sm" disabled={busy || credentials.length > 0} onClick={() => { setError(''); setConfirming(true) }}>{uiT("Cấp tài khoản cho")}{' '}{missing.length}{' '}{uiT("học viên")}</Btn></>}
      {blocked.length > 0 && <p role="alert">{uiT("Cần kiểm tra tài khoản của:")}{' '}{blocked.map((s) => `${s.name} (${s.studentCode})`).join(', ')}{uiT(". Tài khoản đang bị khóa, thu hồi quyền hoặc trùng tên đăng nhập. Vào Phân quyền để kiểm tra.")}</p>}
      {selected.length > 0 && missing.length === 0 && blocked.length === 0 && <p>{uiT("Người nhận xem tại mục Thông báo sau khi đăng nhập bằng tài khoản của mình.")}</p>}
    </>}
    {error && <p className="ra-error" role="alert">{uiT(error)}</p>}
    {confirming && <Dialog title={uiT("Cấp tài khoản học viên")} subtitle={uiT("{0} học viên được chọn", undefined, { "0": missing.length })} onClose={() => { if (!busy) setConfirming(false) }}>
      <div className="ra-dialog"><p>{uiT("Mỗi học viên được cấp một tài khoản theo mã học viên, với mật khẩu riêng. Thao tác này chỉ cấp quyền đăng nhập; chưa gửi thông báo.")}</p>
        <ul>{missing.map((s) => <li key={s.studentId}>{s.studentCode} · {s.name}</li>)}</ul>
        <p>{uiT("Sau khi cấp, hãy tải danh sách mật khẩu và chuyển riêng cho đúng học viên/phụ huynh. Mật khẩu chỉ hiển thị một lần.")}</p>
        {error && <p className="ra-error" role="alert">{uiT(error)}</p>}
        <div className="u-modal__foot"><Btn variant="ghost" disabled={busy} onClick={() => setConfirming(false)}>{uiT("Hủy")}</Btn><Btn disabled={busy} onClick={provision}>{busy ? uiT("Đang cấp tài khoản…") : uiT("Xác nhận cấp tài khoản")}</Btn></div>
      </div>
    </Dialog>}
    {credentials.length > 0 && <Dialog title={uiT("Đã cấp tài khoản")} onClose={() => { if (downloaded) setCredentials([]) }}>
      <div className="ra-dialog"><p>{uiT("Đã cấp")}{' '}{credentials.length}{' '}{uiT("tài khoản. Danh sách có mật khẩu, chỉ tải và chuyển riêng cho người nhận; không đăng công khai.")}</p><p>{uiT("Hãy tải trước khi đóng cửa sổ. Hệ thống không lưu mật khẩu để xem lại.")}</p>
        <Btn onClick={download}>{uiT("Tải danh sách tài khoản")}</Btn>
        <div className="u-modal__foot"><Btn disabled={!downloaded} onClick={() => setCredentials([])}>{uiT("Đã tải, đóng")}</Btn></div>
      </div>
    </Dialog>}
  </div>
}
