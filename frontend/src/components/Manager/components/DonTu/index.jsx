import { useEffect, useRef, useState } from 'react'
import { CheckCircle2, ClipboardList, MessageSquare, RefreshCw, Star, XCircle } from 'lucide-react'
import { Btn, Card, CardHead, Chip, Dialog, Notice, Pills, TextAreaField } from '../../../../common/ui'
import { getManagerInbox, resolveFeedback, reviewLeaveRequest, reviewRegistration } from '../../../../api/inbox'
import { operationError } from '../../../../api/finance'
import { useManager } from '../../layout/ManagerContext'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


const STATUS_META = {
  PENDING: { label: 'Chờ duyệt', tone: 'amber' },
  APPROVED: { label: 'Đã duyệt', tone: 'green' },
  REJECTED: { label: 'Đã từ chối', tone: 'red' },
  RESOLVED: { label: 'Đã xử lý', tone: 'green' },
  RECEIVED: { label: 'Đã ghi nhận', tone: 'blue' },
}

const fmtDateTime = (v) => (v ? new Date(v).toLocaleString('vi-VN') : '—')

export default function DonTu() {
  const { t: uiT } = useUiLanguage()

  const { notify } = useManager()
  const [tab, setTab] = useState('registration')
  const [statusFilter, setStatusFilter] = useState('all')
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [decision, setDecision] = useState(null)
  const [note, setNote] = useState('')
  const [saving, setSaving] = useState(false)
  const savingRef = useRef(false)

  async function reload() {
    setLoading(true)
    setError('')
    try {
      const data = await getManagerInbox()
      setItems((data.items || []).filter((item) => item.type !== 'payment'))
    } catch (err) {
      setError(operationError(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { reload() }, [])

  const countBy = (type) => items.filter((item) => item.type === type).length
  const pendingBy = (type) => items.filter((item) => item.type === type && item.status === 'PENDING').length

  const visibleRows = items.filter((item) => {
    if (item.type !== tab) return false
    if (statusFilter === 'all') return true
    return item.status === statusFilter
  })

  async function submitDecision() {
    if (!decision || savingRef.current) return
    savingRef.current = true
    setSaving(true)
    try {
      const { item, approve } = decision
      const body = { approve, note: note.trim() }
      if (item.type === 'registration') {
        await reviewRegistration(item.id, body)
        notify(approve ? 'Đã duyệt đăng ký lớp và ghi danh học viên.' : 'Đã từ chối yêu cầu đăng ký lớp.')
      } else if (item.type === 'leave') {
        await reviewLeaveRequest(item.id, body)
        notify(approve ? 'Đã duyệt đơn nghỉ/bảo lưu và cập nhật trạng thái học viên.' : 'Đã từ chối đơn nghỉ/bảo lưu.')
      } else if (item.type === 'feedback') {
        await resolveFeedback(item.id, { approve: true, note: note.trim() })
        notify('Đã đánh dấu xử lý phản hồi/khiếu nại và gửi thông báo tới gia đình.')
      }
      setDecision(null)
      setNote('')
      await reload()
    } catch (err) {
      notify(operationError(err))
    } finally {
      savingRef.current = false
      setSaving(false)
    }
  }

  return (
    <div className="u-page">
      <div className="u-toolbar">
        <Pills
          value={tab}
          onChange={(v) => { setTab(v); setStatusFilter('all') }}
          items={[
            { value: 'registration', label: `Đăng ký khóa học (${pendingBy('registration')}/${countBy('registration')})` },
            { value: 'leave', label: `Đơn nghỉ / Bảo lưu (${pendingBy('leave')}/${countBy('leave')})` },
            { value: 'feedback', label: `Phản hồi & Khiếu nại (${pendingBy('feedback')}/${countBy('feedback')})` },
            { value: 'review', label: `Đánh giá lớp (${countBy('review')})` },
          ]}
        />
        <span className="u-grow" />
        <Btn variant="soft" size="sm" icon={RefreshCw} disabled={loading} onClick={reload}>{uiT("Tải lại")}</Btn>
      </div>

      {tab !== 'review' && (
        <div className="u-row" style={{ gap: 8, flexWrap: 'wrap' }}>
          <Pills
            value={statusFilter}
            onChange={setStatusFilter}
            items={[
              { value: 'all', label: 'Tất cả trạng thái' },
              { value: 'PENDING', label: 'Đang chờ xử lý' },
              ...(tab === 'feedback'
                ? [{ value: 'RESOLVED', label: 'Đã xử lý' }]
                : [
                    { value: 'APPROVED', label: 'Đã duyệt' },
                    { value: 'REJECTED', label: 'Đã từ chối' },
                  ]),
            ]}
          />
        </div>
      )}

      {error && (
        <Notice tone="red" title={uiT("Chưa tải được hộp thư đơn từ & phản hồi")}>
          <p>{uiT(error)}</p>
          <Btn size="sm" onClick={reload}>{uiT("Thử lại")}</Btn>
        </Notice>
      )}

      {loading && <p className="u-faint" role="status">{uiT("Đang tải danh sách đơn từ và phản hồi…")}</p>}

      {!loading && !error && visibleRows.length === 0 && (
        <Card>
          <p className="u-faint" style={{ margin: 0 }}>{uiT("Chưa có yêu cầu nào trong mục này. Các đơn đăng ký lớp, đơn xin nghỉ/bảo lưu, khiếu nại và đánh giá từ cổng Học viên/Phụ huynh sẽ hiển thị trực tiếp tại đây.")}</p>
        </Card>
      )}

      {!error && visibleRows.map((item) => {
        const st = STATUS_META[item.status] ?? { label: item.status, tone: 'gray' }
        const Icon = item.type === 'review' ? Star : item.type === 'feedback' ? MessageSquare : ClipboardList
        return (
          <Card key={`${item.type}-${item.id}`}>
            <CardHead title={item.title} sub={uiT("Học viên: {0} · Người gửi: {1} · {2}", undefined, { "0": item.student, "1": item.author, "2": fmtDateTime(item.createdAt) })}>
              <Chip tone={st.tone}>{uiT(st.label)}</Chip>
            </CardHead>
            <div style={{ display: 'grid', gap: 10 }}>
              <div className="u-row" style={{ gap: 8, alignItems: 'flex-start' }}>
                <span className="u-iconcircle"><Icon size={14} /></span>
                <p style={{ margin: 0, fontSize: 13.5, lineHeight: 1.5 }}>{item.details || uiT("Không có nội dung chi tiết.")}</p>
              </div>
              {item.reviewNote && (
                <p className="u-faint" style={{ margin: 0, fontSize: 12.5 }}>
                  <strong>{uiT("Ghi chú xử lý:")}</strong> {item.reviewNote}
                </p>
              )}
              {item.canReview && (
                <div className="u-row" style={{ gap: 8, justifyContent: 'flex-end', flexWrap: 'wrap' }}>
                  {item.type === 'feedback' ? (
                    <Btn size="sm" icon={CheckCircle2} onClick={() => { setDecision({ item, approve: true }); setNote('') }}>{uiT("Đánh dấu đã xử lý")}</Btn>
                  ) : (
                    <>
                      <Btn size="sm" icon={CheckCircle2} onClick={() => { setDecision({ item, approve: true }); setNote('') }}>
                        {item.type === 'registration' ? uiT("Duyệt & Xếp lớp") : uiT("Duyệt đơn")}
                      </Btn>
                      <Btn size="sm" variant="danger-soft" icon={XCircle} onClick={() => { setDecision({ item, approve: false }); setNote('') }}>{uiT("Từ chối")}</Btn>
                    </>
                  )}
                </div>
              )}
            </div>
          </Card>
        )
      })}

      {decision && (
        <Dialog
          title={
            decision.item.type === 'feedback'
              ? uiT("Xác nhận đã xử lý góp ý / khiếu nại")
              : decision.approve
                ? uiT("Duyệt {0}", undefined, { "0": decision.item.title })
                : uiT("Từ chối {0}", undefined, { "0": decision.item.title })
          }
          subtitle={uiT("Học viên: {0}", undefined, { "0": decision.item.student })}
          onClose={() => { if (!saving) setDecision(null) }}
        >
          <div className="u-form" style={{ paddingTop: 6 }}>
            <p style={{ margin: 0, fontSize: 13 }}>{decision.item.details}</p>
            {decision.item.type === 'leave' && decision.approve && (
              <Notice tone="amber" title={uiT("Cập nhật trạng thái học viên tự động")}>
                <p style={{ margin: 0 }}>{uiT("Khi duyệt, hệ thống sẽ tự động chuyển trạng thái học viên sang")}{' '}
                  <strong>{decision.item.requestType === 'HOLD' ? uiT("Bảo lưu (ON_HOLD)") : uiT("Nghỉ học (DROPPED)")}</strong>{' '}{uiT("và gửi thông báo tới phụ huynh.")}</p>
              </Notice>
            )}
            <TextAreaField
              label={decision.approve ? uiT("Ghi chú phản hồi (gửi tới phụ huynh)") : uiT("Lý do từ chối")}
              required={!decision.approve}
              rows={3}
              maxLength={500}
              value={note}
              disabled={saving}
              onChange={(e) => setNote(e.target.value)}
              placeholder={decision.approve ? uiT("Nhập ghi chú xác nhận (không bắt buộc)...") : uiT("Vui lòng nhập lý do từ chối...")}
            />
            <div className="u-modal__foot">
              <Btn variant="ghost" disabled={saving} onClick={() => setDecision(null)}>{uiT("Hủy")}</Btn>
              <Btn
                variant={decision.approve ? 'primary' : 'danger'}
                disabled={saving || (!decision.approve && !note.trim())}
                onClick={submitDecision}
              >
                {saving ? uiT("Đang xử lý…") : decision.approve ? uiT("Xác nhận") : uiT("Xác nhận từ chối")}
              </Btn>
            </div>
          </div>
        </Dialog>
      )}
    </div>
  )
}
