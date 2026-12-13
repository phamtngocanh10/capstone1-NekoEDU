import { useNavigate } from 'react-router-dom'
import { useEffect, useRef, useState } from 'react'
import { BackLink, Btn, Card, CardHead, MiniStat, Notice } from '../../../../common/ui'
import { usePageHeader, useManager } from '../../layout/ManagerContext'
import { getAnnouncements, getAnnouncement, sendAnnouncement, previewAnnouncement } from '../../../../api/announcements'
import { operationError } from '../../../../api/finance'
import RecipientAccountsPanel from '../../../../common/RecipientAccountsPanel'
import { coverageReady } from './tuitionReminderState'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


// Duyệt thông báo học phí và tài khoản nhận thông báo trong ứng dụng.
export default function DuyetThongBao() {
  const { t: uiT } = useUiLanguage()

  const navigate = useNavigate()
  const { notify } = useManager()
  const [notice, setNotice] = useState(null)
  const [detail, setDetail] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)
  const busy = useRef(false)
  async function reloadNotice(id = notice?.id) {
    setLoading(true); setError('')
    try {
      if (id == null) {
        const data = await getAnnouncements()
        id = data.items.find((item) => item.messageType === 'TUITION' && ['draft', 'scheduled'].includes(item.status))?.id
      }
      const result = id == null ? null : await getAnnouncement(id)
      setDetail(result); setNotice(result?.item ?? null)
      return result
    } catch (failure) { setError(operationError(failure)); throw failure }
    finally { setLoading(false) }
  }
  useEffect(() => { reloadNotice().catch((failure) => notify(operationError(failure))) }, [])
  usePageHeader(uiT("Duyệt thông báo học phí"), uiT("Kiểm tra nội dung và tài khoản nhận trước khi gửi trong ứng dụng"))
  const recipientCoverage = detail?.recipientCoverage
  const existingAccountsAudience = detail != null && Object.hasOwn(detail, 'recipientCoverage') && recipientCoverage === null
  const ready = existingAccountsAudience || coverageReady(recipientCoverage)

  async function confirmSend() {
    if (!notice || busy.current) return
    busy.current = true; setSending(true)
    try {
      const fresh = await reloadNotice(notice.id)
      const directAccounts = fresh != null && Object.hasOwn(fresh, 'recipientCoverage') && fresh.recipientCoverage === null
      if (!directAccounts && !coverageReady(fresh?.recipientCoverage)) {
        notify('Chưa gửi thông báo. Hãy cấp hoặc kiểm tra tài khoản của đủ học viên trong danh sách nhận trước.')
        return
      }
      const result = await sendAnnouncement(notice.id)
      const recipients = Array.isArray(result.recipients) ? result.recipients.length : null
      notify(result.item?.status === 'sent'
        ? `Đã phát hành thông báo trong ứng dụng${recipients == null ? '' : ` tới ${recipients} tài khoản`}.`
        : 'Máy chủ đã xử lý yêu cầu. Hãy kiểm tra trạng thái thông báo trong ứng dụng.')
      navigate('/hocphi')
    } catch (failure) { notify(operationError(failure)); await reloadNotice(notice.id).catch(() => {}) }
    finally { busy.current = false; setSending(false) }
  }
  async function sendPreview() {
    if (!notice || busy.current) return
    busy.current = true; setSending(true)
    try { await previewAnnouncement(notice.id); notify('Đã lưu bản xem thử trong thông báo tài khoản của bạn') }
    catch (error) { notify(operationError(error)) }
    finally { busy.current = false; setSending(false) }
  }

  return (
    <div className="u-page">
      <BackLink to="/hocphi">{uiT("Học phí")}</BackLink>
      {error && <Notice tone="red" title={uiT("Chưa tải được thông báo học phí")}><p role="alert">{uiT(error)}</p><Btn size="sm" onClick={() => reloadNotice().catch(() => {})}>{uiT("Thử lại")}</Btn></Notice>}
      <Notice tone="blue" title={uiT("Thông báo trong ứng dụng")}><p>{uiT("Người nhận xem tại mục Thông báo sau khi đăng nhập. Hệ thống chưa hỗ trợ gửi email, SMS hoặc thông báo đẩy ngoài ứng dụng.")}</p></Notice>
      <div className="hp-tiles">
        <MiniStat label={uiT("Người nhận")} value={notice?.audience ?? '—'} />
        <MiniStat label={uiT("Kênh gửi")} value={uiT("Thông báo trong ứng dụng")} />
        <MiniStat label={uiT("Thời điểm gửi")} value={notice?.scheduledAt ?? '—'} />
      </div>
      <Card>
        <CardHead title={uiT("Nội dung thông báo (xem trước)")} />
        <div className="hp-msg">{notice?.content ?? uiT("Chưa có thông báo học phí chờ duyệt.")}</div>
      </Card>
      {notice && recipientCoverage && <RecipientAccountsPanel students={recipientCoverage.students ?? []}
        studentIds={(recipientCoverage.students ?? []).map((student) => student.studentId)} loading={loading}
        onChanged={() => reloadNotice(notice.id)} />}
      {notice && existingAccountsAudience && <p className="u-faint">{uiT("Thông báo này dành cho các tài khoản đang hoạt động hiện có.")}</p>}
      {notice && !loading && !ready && <p role="status" className="u-faint">{uiT("Chưa gửi: danh sách nhận chưa có đủ tài khoản hoạt động hoặc chưa kiểm tra được.")}</p>}
      <div className="u-row">
        <Btn variant="soft" size="md" disabled={loading || sending || !notice} onClick={sendPreview}>{uiT("Xem thử trong tài khoản của tôi")}</Btn>
        <Btn size="md" disabled={loading || sending || !notice || !ready} onClick={confirmSend}>{sending ? uiT("Đang xử lý…") : uiT("Xác nhận gửi trong ứng dụng")}</Btn>
      </div>
    </div>
  )
}
