import { useEffect, useRef, useState } from 'react'
import { Download, Image, RefreshCw } from 'lucide-react'
import { BackLink, Btn, Card, CardHead, Chip, Dialog, Notice, Pills } from '../../../../common/ui'
import { getPaymentRequests, paymentProofSource, reviewPaymentRequest } from '../../../../api/paymentRequests'
import { operationError } from '../../../../api/finance'
import { useManager, usePageHeader } from '../../layout/ManagerContext'
import './paymentRequests.css'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


const STATUS = {
  PENDING: { label: 'Chờ xác nhận', tone: 'amber' },
  APPROVED: { label: 'Đã xác nhận', tone: 'green' },
  REJECTED: { label: 'Đã từ chối', tone: 'red' },
}
const dateTime = (value) => new Date(value).toLocaleString('vi-VN')

export default function PaymentRequests() {
  const { t: uiT } = useUiLanguage()

  usePageHeader(uiT("Xác nhận thanh toán học phí"), uiT("Đối chiếu khoản thu và ảnh hoặc chứng từ PDF chuyển khoản của học viên"))
  const { notify } = useManager()
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState('PENDING')
  const [preview, setPreview] = useState(null)
  const [previewError, setPreviewError] = useState('')
  const [previewUrl, setPreviewUrl] = useState('')
  const [decision, setDecision] = useState(null)
  const [note, setNote] = useState('')
  const [saving, setSaving] = useState(false)
  const savingRef = useRef(false)

  async function reload() {
    setLoading(true); setError('')
    try { setItems((await getPaymentRequests()).items) }
    catch (failure) { setError(operationError(failure)) }
    finally { setLoading(false) }
  }
  useEffect(() => { reload() }, [])
  useEffect(() => {
    if (!preview?.proof) return
    let alive = true
    let url = ''
    setPreviewUrl(''); setPreviewError('')
    paymentProofSource(preview.proof).then((source) => {
      url = source
      if (alive) setPreviewUrl(source)
      else URL.revokeObjectURL(source)
    }).catch((failure) => { if (alive) setPreviewError(operationError(failure)) })
    return () => { alive = false; if (url) URL.revokeObjectURL(url) }
  }, [preview])

  async function confirmDecision() {
    if (!decision || savingRef.current) return
    savingRef.current = true; setSaving(true)
    try {
      await reviewPaymentRequest(decision.item.id, { approve: decision.approve, note: note.trim() })
      notify(decision.approve ? 'Đã xác nhận khoản thu học phí.' : 'Đã từ chối yêu cầu và thông báo cho người gửi.')
      setDecision(null)
      await reload()
    } catch (failure) { notify(operationError(failure)); await reload() }
    finally { savingRef.current = false; setSaving(false) }
  }

  const rows = items.filter((item) => filter === 'all' || item.status === filter)
  return <div className="u-page hp-payment-requests">
    <BackLink to="/hocphi">{uiT("Học phí")}</BackLink>
    <div className="u-toolbar">
      <Pills value={filter} onChange={setFilter} items={[
        { value: 'PENDING', label: `Chờ xác nhận (${items.filter((item) => item.status === 'PENDING').length})` },
        { value: 'all', label: 'Tất cả' },
        { value: 'APPROVED', label: 'Đã xác nhận' },
        { value: 'REJECTED', label: 'Đã từ chối' },
      ]} />
      <span className="u-grow" />
      <Btn variant="soft" icon={RefreshCw} disabled={loading} onClick={reload}>{uiT("Tải lại")}</Btn>
    </div>
    {error && <Notice tone="red" title={uiT("Chưa tải được yêu cầu")}><p role="alert">{uiT(error)}</p></Notice>}
    {loading && <p role="status">{uiT("Đang tải yêu cầu thanh toán…")}</p>}
    {!loading && !error && rows.length === 0 && <Card><p className="hp-payment-requests__empty">{uiT("Không có yêu cầu phù hợp.")}</p></Card>}
    {!error && rows.map((item) => <Card key={item.id}>
      <CardHead title={item.title} />
      <div className="hp-payment-requests__content">
        <div className="u-row"><strong>{item.student}</strong><Chip tone={STATUS[item.status]?.tone}>{uiT(STATUS[item.status]?.label ?? item.status)}</Chip></div>
        <p>{item.details}</p>
        <p className="u-faint">{uiT("Người gửi:")}{' '}{item.author} · {dateTime(item.createdAt)}</p>
        {item.reviewNote && <p>{uiT("Phản hồi:")}{' '}{item.reviewNote}</p>}
        {item.proof
          ? <Btn variant="soft" icon={Image} onClick={() => setPreview(item)}>{item.proof.mime === 'application/pdf' ? uiT("Xem chứng từ PDF") : uiT("Xem ảnh chuyển khoản")}</Btn>
          : <p className="u-faint">{uiT("Yêu cầu này không có tệp chứng từ chuyển khoản.")}</p>}
        {item.canReview && <div className="u-row hp-payment-requests__actions">
          <Btn onClick={() => { setDecision({ item, approve: true }); setNote('') }}>{uiT("Xác nhận đã nhận tiền")}</Btn>
          <Btn variant="danger-soft" onClick={() => { setDecision({ item, approve: false }); setNote('') }}>{uiT("Từ chối")}</Btn>
        </div>}
      </div>
    </Card>)}
    {preview && <Dialog title={preview.proof?.mime === 'application/pdf' ? uiT("Chứng từ chuyển khoản (PDF)") : uiT("Ảnh chuyển khoản")} subtitle={`${preview.student} · ${preview.title}`} size="lg" onClose={() => setPreview(null)}>
      <div className="hp-payment-requests__content">
        {previewError && <p role="alert">{uiT(previewError)}</p>}
        {!previewError && !previewUrl && <p role="status">{uiT("Đang tải chứng từ…")}</p>}
        {previewUrl && <>
          {preview.proof?.mime === 'application/pdf'
            ? <iframe title={uiT("Chứng từ PDF của {0}", undefined, { "0": preview.student })} src={previewUrl} style={{ width: '100%', height: 480, border: '1px solid #cbd5e1', borderRadius: 8 }} />
            : <img className="hp-payment-requests__proof" src={previewUrl} alt={uiT("Ảnh chuyển khoản của {0}", undefined, { "0": preview.student })} />}
          <a className="u-btn u-btn--soft" href={previewUrl} download={preview.proof.name}><Download size={15} />{uiT("Tải chứng từ chuyển khoản")}</a>
        </>}
      </div>
    </Dialog>}
    {decision && <Dialog title={decision.approve ? uiT("Xác nhận đã nhận học phí") : uiT("Từ chối yêu cầu thanh toán")} subtitle={decision.item.student} onClose={() => { if (!saving) setDecision(null) }}>
      <div className="hp-payment-requests__content">
        <p>{decision.item.details}</p>
        <p>{decision.approve ? uiT("Chỉ xác nhận sau khi đã kiểm tra khoản tiền trung tâm thực nhận. Hệ thống sẽ ghi nhận khoản thu và cập nhật công nợ.") : uiT("Khoản học phí chưa được ghi nhận. Người gửi sẽ nhận phản hồi để kiểm tra và gửi lại.")}</p>
        <label className="hp-payment-requests__note">{decision.approve ? uiT("Ghi chú") : uiT("Lý do từ chối")}
          <textarea value={note} maxLength={1000} rows={3} disabled={saving} onChange={(event) => setNote(event.target.value)} />
        </label>
        <div className="u-row hp-payment-requests__actions">
          <Btn variant="ghost" disabled={saving} onClick={() => setDecision(null)}>{uiT("Đóng")}</Btn>
          <Btn variant={decision.approve ? 'primary' : 'danger'} disabled={saving || (!decision.approve && !note.trim())} onClick={confirmDecision}>{saving ? uiT("Đang xử lý…") : decision.approve ? uiT("Xác nhận khoản thu") : uiT("Xác nhận từ chối")}</Btn>
        </div>
      </div>
    </Dialog>}
  </div>
}
