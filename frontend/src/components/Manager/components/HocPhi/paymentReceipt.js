const METHODS = { CASH: 'Tiền mặt', BANK_TRANSFER: 'Chuyển khoản', MOMO: 'MoMo', VNPAY: 'VNPAY' }
const escape = (value) => String(value ?? '').replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char])
const money = (value) => `${new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 }).format(value)} đ`
const monthKey = (value) => typeof value === 'string' && /^\d{4}-(0[1-9]|1[0-2])(?:$|-)/.test(value) ? value.slice(0, 7) : null
export const receiptMonthLabel = (value) => monthKey(value)?.split('-').reverse().join('/') ?? 'Chưa có kỳ học phí'
export const invoiceBillingMonth = (invoice) => monthKey(invoice.billingMonth)
export const receiptMonths = (invoices) => [...new Set(invoices.map(invoiceBillingMonth).filter(Boolean))].sort().reverse()
const paidDate = (value) => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}/.test(value) ? value.slice(0, 10).split('-').reverse().join('/') : '—'

// Billing month belongs to the invoice. A late or split payment keeps that month.
// Never manufacture a transaction from invoice.paid, a due date or a source total.
export function buildPaymentReceipt({ student, invoices, payments, month, invoiceId, paymentId }) {
  if (!monthKey(month) || month.length !== 7) throw new Error('Chọn tháng học phí trước khi in.')
  const scopedInvoices = invoices.filter((invoice) => invoiceBillingMonth(invoice) === month
    && (invoiceId == null || String(invoice.backendId) === String(invoiceId)))
  const byId = new Map(scopedInvoices.map((invoice) => [String(invoice.backendId), invoice]))
  const transactions = payments.filter((payment) => byId.has(String(payment.invoice_id))
    && (paymentId == null || String(payment.id) === String(paymentId))
    && typeof payment.amount === 'number' && Number.isFinite(payment.amount) && payment.amount > 0)
    .map((payment) => ({ ...payment, invoice: byId.get(String(payment.invoice_id)) }))
    .sort((a, b) => String(a.paid_at).localeCompare(String(b.paid_at)) || String(a.id).localeCompare(String(b.id)))
  if (!transactions.length) throw new Error('Tháng học phí này chưa có giao dịch thanh toán để in.')
  const total = transactions.reduce((sum, payment) => sum + payment.amount, 0)
  const verified = transactions.filter((payment) => payment.reconciliationStatus === 'VERIFIED').reduce((sum, payment) => sum + payment.amount, 0)
  const pending = transactions.filter((payment) => payment.reconciliationStatus === 'PENDING').reduce((sum, payment) => sum + payment.amount, 0)
  return { student, month, transactions, total, verified, pending, unverified: total - verified - pending, singlePayment: paymentId != null }
}

// These styles are used only inside the isolated receipt document, never the app.
export const receiptPrintCSS = `
  @page { size: A4 portrait; margin: 16mm; }
  * { box-sizing: border-box; }
  body { margin: 0; background: #fff; color: #172d3b; font: 13px/1.55 Arial, sans-serif; }
  .neko-receipt { max-width: 780px; margin: 0 auto; }
  .neko-receipt header { display: flex; justify-content: space-between; gap: 20px; border-bottom: 3px solid #147d87; padding-bottom: 16px; }
  .neko-receipt .brand { font-size: 25px; font-weight: 800; letter-spacing: 1px; }
  .neko-receipt .muted { color: #536775; font-size: 11px; }
  .neko-receipt h1 { margin: 27px 0 5px; text-align: center; font-size: 22px; letter-spacing: .6px; }
  .neko-receipt .period { text-align: center; margin: 0 0 24px; }
  .neko-receipt dl { display: grid; grid-template-columns: 1fr 1fr; gap: 12px 25px; margin: 0 0 22px; }
  .neko-receipt dt { color: #536775; font-size: 11px; }
  .neko-receipt dd { margin: 2px 0 0; font-weight: 600; }
  .neko-receipt table { width: 100%; border-collapse: collapse; font-size: 11px; }
  .neko-receipt thead { display: table-header-group; }
  .neko-receipt tr { break-inside: avoid; }
  .neko-receipt th { background: #edf5f5; border-top: 1px solid #a8bfc2; text-align: left; }
  .neko-receipt th, .neko-receipt td { padding: 10px 7px; border-bottom: 1px solid #ccd7dd; vertical-align: top; overflow-wrap: anywhere; }
  .neko-receipt .amount { text-align: right; white-space: nowrap; }
  .neko-receipt .totals { margin: 18px 0 20px auto; width: 340px; max-width: 100%; break-inside: avoid; }
  .neko-receipt .totals p { display: flex; justify-content: space-between; gap: 16px; margin: 7px 0; }
  .neko-receipt .total { border-top: 2px solid #147d87; padding-top: 10px; font-size: 15px; font-weight: 700; }
  .neko-receipt .note { padding: 12px 14px; border: 1px solid #ccd7dd; font-size: 11px; break-inside: avoid; }
  .neko-receipt .signatures { display: flex; justify-content: space-around; text-align: center; margin-top: 32px; min-height: 100px; break-inside: avoid; }
  .neko-receipt footer { border-top: 1px solid #ccd7dd; padding-top: 10px; margin-top: 20px; color: #536775; font-size: 10px; }
  @media print { body { print-color-adjust: exact; -webkit-print-color-adjust: exact; } }
`

export function paymentReceiptDocument(receipt) {
  const classes = [...new Set(receipt.transactions.map((payment) => payment.invoice.className).filter(Boolean))]
  const classLabel = classes.length ? classes.join(', ') : receipt.student.className || '—'
  const rows = receipt.transactions.map((payment) => {
    const status = payment.reconciliationStatus === 'VERIFIED' ? 'Đã đối soát' : payment.reconciliationStatus === 'PENDING' ? 'Chờ đối soát' : 'Chưa xác định đối soát'
    return `<tr><td><strong>${escape(payment.payment_code || `ID ${payment.id}`)}</strong><br><span class="muted">${payment.receipt_no ? `Số biên lai: ${escape(payment.receipt_no)}` : 'Chưa có số biên lai phát hành'}</span></td>
      <td>${escape(payment.invoice.id)}<br><span class="muted">${escape(payment.invoice.item)}</span></td>
      <td>${escape(paidDate(payment.paid_at))}<br><span class="muted">${escape(METHODS[payment.method] || payment.method || '—')}</span></td>
      <td class="amount">${escape(money(payment.amount))}</td><td>${status}</td></tr>`
  }).join('')
  return `<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>Thanh toán học phí ${escape(receiptMonthLabel(receipt.month))} · ${escape(receipt.student.id)}</title><style>${receiptPrintCSS}</style></head><body>
    <main class="neko-receipt"><header><div><div class="brand">NEKO EDU</div><div class="muted">English Center Platform</div></div><div class="muted">BẢN IN GIAO DỊCH HỌC PHÍ<br>Kỳ học phí ${escape(receiptMonthLabel(receipt.month))}</div></header>
    <h1>${receipt.singlePayment ? 'XÁC NHẬN GIAO DỊCH HỌC PHÍ' : 'TỔNG HỢP THANH TOÁN HỌC PHÍ'}</h1><p class="period">Tháng học phí: <strong>${escape(receiptMonthLabel(receipt.month))}</strong></p>
    <dl><div><dt>Học viên</dt><dd>${escape(receipt.student.name)}</dd></div><div><dt>Mã học viên</dt><dd>${escape(receipt.student.id)}</dd></div><div><dt>Lớp học</dt><dd>${escape(classLabel)}</dd></div><div><dt>Phạm vi bản in</dt><dd>${receipt.transactions.length} giao dịch thuộc kỳ học phí đã chọn</dd></div></dl>
    <table aria-label="Các giao dịch thanh toán"><thead><tr><th>Mã giao dịch / biên lai</th><th>Hóa đơn / khoản thu</th><th>Ngày nhận / hình thức</th><th class="amount">Số tiền</th><th>Đối soát</th></tr></thead><tbody>${rows}</tbody></table>
    <div class="totals"><p><span>Đã đối soát</span><strong>${escape(money(receipt.verified))}</strong></p>${receipt.pending ? `<p><span>Chờ đối soát</span><strong>${escape(money(receipt.pending))}</strong></p>` : ''}${receipt.unverified ? `<p><span>Chưa xác định đối soát</span><strong>${escape(money(receipt.unverified))}</strong></p>` : ''}<p class="total"><span>Tổng tiền ghi nhận</span><strong>${escape(money(receipt.total))}</strong></p></div>
    <p class="note">Chỉ tổng hợp các lần thanh toán thuộc hóa đơn của tháng học phí ${escape(receiptMonthLabel(receipt.month))}; ngày nhận tiền có thể khác tháng học phí. Khoản chờ đối soát chưa được xác nhận đã đối soát. Bản tổng hợp không thay thế biên lai chính thức; số biên lai chỉ hiển thị khi đã được phát hành.</p>
    <div class="signatures"><div><strong>Người nộp tiền</strong><br><span class="muted">Ký, ghi rõ họ tên nếu đối chiếu trực tiếp</span></div><div><strong>Đại diện trung tâm</strong><br><span class="muted">Ký, ghi rõ họ tên nếu xác nhận</span></div></div>
    <footer>NEKO EDU · Bản in từ các giao dịch đã ghi nhận trong hệ thống.</footer></main></body></html>`
}

// An isolated iframe prevents navigation, global stats and other months from
// entering the print tree. The parent application's window.print is never used.
export function printPaymentReceipt(receipt) {
  const html = paymentReceiptDocument(receipt)
  return new Promise((resolve, reject) => {
    const frame = document.createElement('iframe')
    frame.title = 'Bản in thanh toán học phí'
    frame.setAttribute('aria-hidden', 'true')
    frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:800px;height:1000px;border:0'
    let cleanupTimer
    const cleanup = () => { clearTimeout(cleanupTimer); frame.remove() }
    frame.onload = () => {
      try {
        if (!frame.contentWindow) throw new Error('Không mở được bản in thanh toán.')
        frame.contentWindow.addEventListener('afterprint', cleanup, { once: true })
        cleanupTimer = setTimeout(cleanup, 120000)
        frame.contentWindow.focus()
        frame.contentWindow.print()
        resolve()
      } catch (error) { cleanup(); reject(error) }
    }
    frame.onerror = () => { cleanup(); reject(new Error('Không tải được bản in thanh toán.')) }
    frame.srcdoc = html
    document.body.appendChild(frame)
  })
}
