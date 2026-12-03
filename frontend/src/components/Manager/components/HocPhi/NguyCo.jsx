import { useEffect, useRef, useState } from 'react'
import { TriangleAlert } from 'lucide-react'
import { BackLink, Btn, Card, DataTable, Notice } from '../../../../common/ui'
import { vnd } from '../../../../common/format'
import { usePageHeader, useManager } from '../../layout/ManagerContext'
import { getTuitionRisks, remindTuitionRisk, operationError } from '../../../../api/finance'
import { getRecipientAccounts } from '../../../../api/recipientAccounts'
import RecipientAccountsPanel from '../../../../common/RecipientAccountsPanel'
import { recipientStatusLabel, tuitionRecipient, tuitionReminderFeedback } from './tuitionReminderState'

// Figma 14.1 — Học viên nguy cơ chậm học phí
export default function NguyCo() {
  const { notify } = useManager()
  usePageHeader('Học viên nguy cơ chậm học phí', 'Cảnh báo đã lưu dựa trên lịch sử thanh toán và công nợ')
  const [RISKS, setRisks] = useState([])
  const [coverage, setCoverage] = useState(null)
  const [selectedIds, setSelectedIds] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [sending, setSending] = useState(null)
  const busy = useRef(false)
  async function refresh() {
    setLoading(true); setError('')
    try {
      const [data, recipients] = await Promise.all([getTuitionRisks(), getRecipientAccounts()])
      setRisks(data.items); setCoverage(recipients)
    } catch (failure) { setError(operationError(failure)); throw failure }
    finally { setLoading(false) }
  }
  useEffect(() => { refresh().catch((error) => notify(operationError(error))) }, [])
  const total = RISKS.reduce((sum, student) => sum + student.debt, 0)

  async function remindStudent(student) {
    if (busy.current) return
    busy.current = true; setSending(student.id)
    try {
      const fresh = await getRecipientAccounts()
      setCoverage(fresh)
      const recipient = tuitionRecipient(fresh, student.studentId)
      if (recipient?.status !== 'READY' || !recipient.recipientCount) {
        setSelectedIds([student.studentId])
        notify(`${student.name}: ${recipientStatusLabel(recipient?.status)}. Kiểm tra mục tài khoản người nhận trước khi gửi.`)
        return
      }
      const result = await remindTuitionRisk(student.id)
      notify(tuitionReminderFeedback(result, student.name))
      await refresh()
    } catch (failure) {
      setSelectedIds([student.studentId])
      // A concurrent lock/unlink is rejected by the backend, which is authoritative.
      const rejected = failure.response?.data?.errors?.recipientCoverage
      if (rejected?.students) setCoverage((current) => ({ ...current, students: [
        ...(current?.students ?? []).filter((item) => !rejected.students.some((row) => row.studentId === item.studentId)), ...rejected.students,
      ] }))
      notify(operationError(failure))
    } finally { busy.current = false; setSending(null) }
  }

  const toggleStudent = (id, checked) => setSelectedIds((current) => checked ? [...new Set([...current, id])] : current.filter((value) => value !== id))

  const columns = [
    { key: 'selected', label: 'Chọn', width: '6%', render: (r) => <input type="checkbox" aria-label={`Chọn tài khoản nhận cho ${r.name}`} checked={selectedIds.includes(r.studentId)} onChange={(event) => toggleStudent(r.studentId, event.target.checked)} /> },
    { key: 'name', label: 'Học viên', width: '20%', render: (r) => <strong>{r.name}</strong> },
    { key: 'className', label: 'Lớp', width: '14%' },
    { key: 'debt', label: 'Còn nợ', width: '14%', render: (r) => <strong className="u-bad">{vnd(r.debt)}</strong> },
    { key: 'reason', label: 'Căn cứ cảnh báo', width: '26%' },
    {
      key: 'act', label: 'Thông báo trong ứng dụng', width: '20%',
      render: (r) => (
        <div><small className="u-faint" style={{ display: 'block', marginBottom: 6 }}>{recipientStatusLabel(tuitionRecipient(coverage, r.studentId)?.status)}</small>
          <Btn variant="soft" size="sm" disabled={loading || sending != null} onClick={() => remindStudent(r)}>
            {sending === r.id ? 'Đang kiểm tra…' : tuitionRecipient(coverage, r.studentId)?.status === 'READY' ? 'Nhắc trong ứng dụng' : 'Kiểm tra tài khoản'}
          </Btn>
        </div>
      ),
    },
  ]

  return (
    <div className="u-page">
      <BackLink to="/hocphi">Học phí</BackLink>
      <Notice tone="blue" title="Nhắc học phí trong ứng dụng"><p>Thông báo được gửi tới tài khoản đang hoạt động liên kết với học viên. Không gửi email hoặc SMS. Thông báo giống nhau còn chưa đọc sẽ được giữ nguyên để tránh trùng.</p></Notice>
      {error && <Notice tone="red" title="Chưa tải được danh sách và tài khoản người nhận"><p role="alert">{error}</p><Btn size="sm" onClick={() => refresh().catch(() => {})}>Thử lại</Btn></Notice>}
      <div className="hp-alert">
        <TriangleAlert size={20} />
        <div>
          <strong>{RISKS.length} học viên · tổng công nợ liên quan {vnd(total)}</strong>
          <small>Rà soát công nợ và hạn thanh toán của từng hóa đơn</small>
        </div>
      </div>
      <Card><DataTable columns={columns} rows={RISKS} chevron={false} empty={loading ? 'Đang kiểm tra cảnh báo và tài khoản nhận…' : 'Chưa có cảnh báo học phí cần rà soát.'} /></Card>
      <RecipientAccountsPanel students={coverage?.students ?? []} studentIds={selectedIds} loading={loading} onChanged={refresh} />
    </div>
  )
}
