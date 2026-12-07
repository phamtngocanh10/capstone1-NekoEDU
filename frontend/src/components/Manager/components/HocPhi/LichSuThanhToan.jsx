import { useEffect, useRef, useState } from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'
import { CircleCheck, Plus } from 'lucide-react'
import { Avatar, BackLink, Btn, Card, CardHead, Chip, DataTable, FormModal, MiniStat } from '../../../../common/ui'
import { todayText, vnd } from '../../../../common/format'
import { usePageHeader, useManager } from '../../layout/ManagerContext'
import { getPayments, collectPayment as savePayment, encodeFiles, sqlDate, operationError } from '../../../../api/finance'
import DataSourceNotice from '../../../../common/DataSourceNotice'
import { canCollectPayment, collectableInvoices, hasPendingReconciliation } from './data'
import { buildPaymentReceipt, invoiceBillingMonth, printPaymentReceipt, receiptMonthLabel, receiptMonths } from './paymentReceipt'
import './paymentHistory.css'

const STATUS = { paid: ['green', 'Đã đóng'], upcoming: ['gray', 'Chưa đến hạn'], soon: ['gray', 'Chưa đến hạn'], overdue: ['red', 'Quá hạn'], pending: ['amber', 'Chờ đối soát'] }
const money = (s) => Number(String(s).replace(/[^\d-]/g, '')) || 0

// Figma 14.3 (lịch sử thanh toán) + 14.4 (thu tiền học phí)
export default function LichSuThanhToan() {
  const { state } = useLocation()
  const [searchParams, setSearchParams] = useSearchParams()
  const { notify } = useManager()
  usePageHeader('Lịch sử thanh toán', 'Hóa đơn và các lần thanh toán của học viên')
  const [student, setStudent] = useState(state?.student ?? { name: '—', id: searchParams.get('student') ?? '', className: '—', joined: '—' })
  const studentCode = state?.student?.id ?? searchParams.get('student')
  const [invoices, setInvoices] = useState([])
  const [payments, setPayments] = useState([])
  const [selectedMonth, setSelectedMonth] = useState('')
  const [printing, setPrinting] = useState(false)
  const [collecting, setCollecting] = useState(false)
  const [snapshot, setSnapshot] = useState({})
  const paymentRequest = useRef('')
  const submitting = useRef(false)
  const unpaid = collectableInvoices(invoices)
  const pending = invoices.filter(hasPendingReconciliation)
  const totalPaid = invoices.reduce((total, invoice) => total + invoice.paid, 0)
  const debt = invoices.reduce((total, invoice) => total + invoice.balance, 0)
  const months = receiptMonths(invoices)
  const visibleInvoices = invoices.filter((invoice) => invoiceBillingMonth(invoice) === selectedMonth)
  const invoicePaymentCount = (invoice) => payments.filter((payment) => String(payment.invoice_id) === String(invoice.backendId)
    && typeof payment.amount === 'number' && Number.isFinite(payment.amount) && payment.amount > 0).length
  const hasPayments = (invoice) => invoicePaymentCount(invoice) > 0
  const totalInstallments = payments.filter((p) => typeof p.amount === 'number' && Number.isFinite(p.amount) && p.amount > 0).length
  const canPrintMonth = visibleInvoices.some(hasPayments)
  async function refresh() {
    if (!studentCode) return
    const data = await getPayments(studentCode)
    setInvoices(data.items); setPayments(data.payments ?? []); setStudent(data.student)
    setSelectedMonth((current) => receiptMonths(data.items).includes(current) ? current : receiptMonths(data.items)[0] ?? '')
    setSnapshot({ source: data.dataSource, asOf: data.dataAsOf })
    return data
  }
  useEffect(() => {
    if (studentCode) { setSearchParams({ student: studentCode }, { replace: true }); refresh().catch((error) => notify(operationError(error))) }
  }, [studentCode])

  async function printSelection(invoiceId) {
    setPrinting(true)
    try {
      await printPaymentReceipt(buildPaymentReceipt({ student, invoices, payments, month: selectedMonth, invoiceId }))
    } catch (error) { notify(error.message) }
    finally { setPrinting(false) }
  }

  async function collectPayment(form) {
    if (submitting.current) return
    const invoice = unpaid.find((item) => String(item.id) === String(form.invoice))
    const amount = money(form.amount)
    if (!canCollectPayment(invoice, amount)) {
      notify('Số tiền thu phải lớn hơn 0 và không vượt quá số dư còn phải đóng. Tiền chờ đối soát đã được ghi nhận.')
      return
    }
    submitting.current = true
    try {
      const recorded = await savePayment({ invoice: form.invoice, amount: money(form.amount), date: sqlDate(form.date),
        request_id: paymentRequest.current,
        method: { 'Tiền mặt': 'CASH', 'Chuyển khoản': 'BANK_TRANSFER', 'VNPAY': 'VNPAY' }[form.method],
        files: await encodeFiles([form.proof]), receipt: Boolean(form.receipt) })
      const updated = await refresh(); setCollecting(false)
      notify(`Đã ghi nhận thu ${vnd(money(form.amount))} của ${student.name}${recorded.receipt_no ? ` · ${recorded.receipt_no}` : ''}`)
      if (form.receipt) {
        setPrinting(true)
        try {
          const paidInvoice = updated.items.find((item) => String(item.id) === String(form.invoice))
          const month = paidInvoice ? invoiceBillingMonth(paidInvoice) : null
          if (!month) throw new Error('Hóa đơn chưa có tháng học phí để lập bản in.')
          if (recorded.payment_id == null) throw new Error('Chưa nhận được mã giao dịch vừa thu để in riêng.')
          setSelectedMonth(month)
          await printPaymentReceipt(buildPaymentReceipt({ student: updated.student, invoices: updated.items,
            payments: updated.payments ?? [], month, invoiceId: paidInvoice.backendId, paymentId: recorded.payment_id }))
        } catch (error) { notify(`Thanh toán đã được ghi nhận. Chưa in được: ${error.message}`) }
        finally { setPrinting(false) }
      }
    } catch (error) { notify(operationError(error)) }
    finally { submitting.current = false }
  }

  const columns = [
    { key: 'id', label: 'Mã hóa đơn', width: '15%', render: (i) => <strong>{i.id}</strong> },
    { key: 'item', label: 'Khoản thu', width: '15%', className: 'u-tight' },
    {
      key: 'amount',
      label: 'Số tiền & Tiến độ',
      width: '17%',
      render: (i) => {
        const count = invoicePaymentCount(i)
        return (
          <div>
            <strong>{vnd(i.amount)}</strong>
            <small className="u-faint" style={{ display: 'block', lineHeight: 1.35 }}>
              Đã đóng: {vnd(i.paid)}{count > 0 ? ` (${count} đợt)` : ''}{i.balance > 0 ? ` · Còn: ${vnd(i.balance)}` : ''}
            </small>
          </div>
        )
      },
    },
    { key: 'due', label: 'Hạn đóng', width: '10%' },
    { key: 'paidAt', label: 'Ngày đóng', width: '10%' },
    { key: 'method', label: 'Hình thức', width: '10%' },
    { key: 'status', label: 'Trạng thái', width: '12%', render: (i) => {
      const status = STATUS[hasPendingReconciliation(i) ? 'pending' : i.status] ?? ['gray', 'Chưa xác định']
      return <Chip tone={status[0]}>{status[1]}</Chip>
    } },
    { key: 'print', label: 'Bản in', width: '11%', render: (i) => <Btn size="sm" variant="ghost" disabled={printing || !hasPayments(i)} onClick={() => printSelection(i.backendId)}>In hóa đơn này</Btn> },
  ]

  return (
    <div className="u-page">
      <DataSourceNotice {...snapshot} />
      <BackLink to={`/hocvien/${student.id}`}>{student.name}</BackLink>
      <Card className="hv-profile hp-payment-profile">
        <Avatar name={student.name} size={56} tone="soft" />
        <div className="u-grow">
          <h2>{student.name}</h2>
          <p>Mã HV: {student.id} · Lớp {student.className} · Nhập học {student.joined ?? '—'}</p>
          <Chip tone={debt > 0 ? 'red' : pending.length ? 'amber' : 'green'}>{debt > 0 ? 'Còn công nợ' : pending.length ? 'Đã nhận đủ tiền · chờ đối soát' : 'Đã thanh toán'}</Chip>
        </div>
        <Btn variant="ghost" disabled={printing || !canPrintMonth} onClick={() => printSelection()}>In tháng đã chọn</Btn>
        <Btn icon={Plus} disabled={!unpaid.length} onClick={() => { paymentRequest.current = crypto.randomUUID(); setCollecting(true) }}>Thu tiền học phí</Btn>
      </Card>

      <div className="u-grid u-grid--4">
        <MiniStat label="Tổng đã đóng" value={vnd(totalPaid)} delta={totalInstallments > 0 ? `${totalInstallments} đợt đã thu` : undefined} tone="success" lg />
        <MiniStat label="Số dư còn phải đóng" value={vnd(debt)} tone={debt > 0 ? 'danger' : undefined} lg />
        <MiniStat label="Kỳ học phí tiếp theo" value={unpaid[0]?.due ?? '—'} lg />
        <MiniStat label="Hình thức thường dùng" value={invoices.find((i) => i.method !== '—')?.method ?? '—'} lg />
      </div>

      <Card className="hp-payment-history">
        <CardHead title={`Hóa đơn và thanh toán · ${receiptMonthLabel(selectedMonth)}`}>
          <label className="hp-payment-month">Tháng học phí<select aria-label="Chọn tháng học phí để xem và in" value={selectedMonth} onChange={(event) => setSelectedMonth(event.target.value)}>
            {!months.length && <option value="">Chưa có tháng học phí</option>}
            {months.map((month) => <option key={month} value={month}>{receiptMonthLabel(month)}</option>)}
          </select></label>
        </CardHead>
        <p className="u-faint" style={{ marginBottom: 12, fontSize: 12.5 }}>
          <strong>Quy định thanh toán:</strong> Quầy giáo vụ hỗ trợ thu học phí <strong>1 lần hoặc chia nhiều đợt</strong> (tự động cộng dồn số đã đóng và cập nhật số dư còn lại). Cổng Học viên / Phụ huynh trực tuyến áp dụng thanh toán <strong>1 lần toàn bộ số dư còn lại</strong>.
        </p>
        {pending.length > 0 && <p className="u-faint" style={{ marginBottom: 12 }}>{pending.length} hóa đơn có khoản tiền chờ đối soát. Tiền đã nhận được tính vào tổng đã đóng; không thu lại khoản này.</p>}
        <DataTable columns={columns} rows={visibleInvoices} chevron={false} empty="Chưa có hóa đơn thuộc tháng học phí đã chọn." />
        <p className="u-faint" style={{ marginTop: 14, fontSize: 11.5 }}>Bản in chỉ gồm các giao dịch của tháng học phí đã chọn, kể cả các lần trả chậm hoặc trả nhiều lần. Chọn “In hóa đơn này” để giới hạn một hóa đơn.</p>
        {selectedMonth && !canPrintMonth && <p role="status" className="u-faint">Tháng học phí này chưa có giao dịch thanh toán để in.</p>}
        {invoices.some((invoice) => !invoiceBillingMonth(invoice)) && <p role="status" className="u-faint">Có hóa đơn chưa có thông tin tháng học phí; cần bổ sung trước khi lập bản in.</p>}
      </Card>

      {collecting && (
        <FormModal
          title="Thu tiền học phí"
          subtitle={`Ghi nhận thanh toán cho học viên ${student.name}`}
          fields={[
            { name: 'invoice', label: 'Khoản cần thu', type: 'select', full: true, options: unpaid.map((i) => ({ value: i.id, label: `${i.id} · ${i.item.split(' · ')[0]} · ${vnd(i.balance)}` })), required: true, resets: ['amount'] },
            { name: 'amount', label: 'Số tiền thu', placeholder: '0đ', required: true, hint: 'Có thể thu 1 lần đủ số dư hoặc nhập số tiền thấp hơn để thu nhiều đợt.' },
            { name: 'date', label: 'Ngày thu', type: 'date' },
            { name: 'method', label: 'Hình thức thanh toán', type: 'radio', full: true, options: ['Tiền mặt', 'Chuyển khoản', 'VNPAY'], cols: 3 },
            { name: 'proof', type: 'file', placeholder: 'Kéo thả file vào đây', hint: 'Ảnh chuyển khoản / chứng từ (không bắt buộc)' },
            { name: 'receipt', type: 'check', label: 'In xác nhận giao dịch vừa thu' },
          ]}
          initial={{ invoice: unpaid[0]?.id ?? '', amount: unpaid[0] ? vnd(unpaid[0].balance) : '', date: todayText(), method: 'Chuyển khoản', receipt: true }}
          submitLabel="Xác nhận thu"
          submitIcon={CircleCheck}
          cancelVariant="ghost"
          onSubmit={collectPayment}
          onClose={() => setCollecting(false)}
        />
      )}
    </div>
  )
}
