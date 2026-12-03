// Receipt print regression checks. Isolated fixtures only; no API/SQL writes.
import assert from 'node:assert/strict'
import fs from 'node:fs'
import { buildPaymentReceipt, paymentReceiptDocument, printPaymentReceipt, receiptMonths } from '../src/components/Manager/components/HocPhi/paymentReceipt.js'

const student = { id: 'HV-TEST', name: 'Học viên kiểm thử', className: 'Lớp kiểm thử' }
const invoices = [
  { id: 'HD-JUL', backendId: 71, billingMonth: '2026-07-01', item: 'Học phí tháng 7' },
  { id: 'HD-AUG', backendId: 81, billingMonth: '2026-08-01', item: 'Học phí tháng 8' },
  { id: 'HD-SEP', backendId: 91, billingMonth: '2026-09-01', item: 'Học phí tháng 9' },
  { id: 'HD-SEP-SECOND', backendId: 92, billingMonth: '2026-09-01', item: 'Khoản thứ hai tháng 9' },
  { id: 'HD-OCT', backendId: 101, billingMonth: '2026-10-01', item: 'Học phí chưa đóng' },
  { id: 'HD-NO-MONTH', backendId: 102, item: 'Chưa biết kỳ' },
]
const payments = [
  { id: 1, payment_code: 'PAY-JUL', invoice_id: 71, amount: 700000, paid_at: '2026-09-12T12:00:00+07:00', method: 'CASH', reconciliationStatus: 'VERIFIED', receipt_no: null },
  { id: 2, payment_code: 'PAY-AUG', invoice_id: 81, amount: 800000, paid_at: '2026-09-13T12:00:00+07:00', method: 'BANK_TRANSFER', reconciliationStatus: 'VERIFIED', receipt_no: null },
  { id: 3, payment_code: 'PAY-SEP-EARLY', invoice_id: 91, amount: 400000, paid_at: '2026-08-31T12:00:00+07:00', method: 'BANK_TRANSFER', reconciliationStatus: 'VERIFIED', receipt_no: null },
  { id: 4, payment_code: 'PAY-SEP-LATE', invoice_id: 91, amount: 600000, paid_at: '2026-10-02T12:00:00+07:00', method: 'CASH', reconciliationStatus: 'PENDING', receipt_no: null },
  { id: 5, payment_code: 'PAY-SEP-SECOND', invoice_id: 92, amount: 200000, paid_at: '2026-09-09T12:00:00+07:00', method: 'CASH', reconciliationStatus: 'VERIFIED', receipt_no: 'BL-EXISTING' },
  { id: 6, payment_code: 'PAY-UNKNOWN-MONTH', invoice_id: 102, amount: 300000, paid_at: '2026-09-10', reconciliationStatus: 'VERIFIED' },
]
const input = { student, invoices, payments, month: '2026-09' }
assert.deepEqual(receiptMonths(invoices), ['2026-10', '2026-09', '2026-08', '2026-07'])
const september = buildPaymentReceipt(input)
assert.deepEqual(september.transactions.map((payment) => payment.id), [3, 5, 4])
assert.equal(september.total, 1200000)
assert.equal(september.verified, 600000)
assert.equal(september.pending, 600000)
assert.equal(september.unverified, 0)
const html = paymentReceiptDocument(september)
assert.ok(html.includes('<html lang="vi">') && html.includes('@page { size: A4 portrait'))
assert.ok(html.includes('PAY-SEP-EARLY') && html.includes('PAY-SEP-LATE') && html.includes('PAY-SEP-SECOND'))
assert.ok(!html.includes('PAY-JUL') && !html.includes('PAY-AUG') && !html.includes('PAY-UNKNOWN-MONTH'))
assert.ok(html.includes('31/08/2026') && html.includes('02/10/2026'))
assert.ok(html.includes('Chờ đối soát') && html.includes('chưa được xác nhận đã đối soát'))
assert.ok(html.includes('BL-EXISTING') && html.includes('Chưa có số biên lai phát hành'))
assert.ok(!/sidebar|app-shell|Tổng đã đóng|Nekoedudulieu|Nguồn dữ liệu|<nav\b/i.test(html))
const july = buildPaymentReceipt({ ...input, month: '2026-07' })
assert.deepEqual(july.transactions.map((payment) => payment.id), [1])
assert.equal(july.total, 700000)
const invoiceOnly = buildPaymentReceipt({ ...input, invoiceId: 91 })
assert.deepEqual(invoiceOnly.transactions.map((payment) => payment.id), [3, 4])
assert.equal(invoiceOnly.total, 1000000)
const justRecorded = buildPaymentReceipt({ ...input, invoiceId: 91, paymentId: 4 })
assert.deepEqual(justRecorded.transactions.map((payment) => payment.id), [4])
const newHTML = paymentReceiptDocument(justRecorded)
assert.ok(newHTML.includes('XÁC NHẬN GIAO DỊCH') && !newHTML.includes('PAY-SEP-EARLY') && !newHTML.includes('PAY-SEP-SECOND'))
assert.equal(justRecorded.verified, 0)
assert.throws(() => buildPaymentReceipt({ ...input, month: '2026-10' }), /chưa có giao dịch/)
assert.throws(() => buildPaymentReceipt({ ...input, month: '' }), /Chọn tháng/)
assert.throws(() => buildPaymentReceipt({ ...input, month: '2026-13' }), /Chọn tháng/)
assert.throws(() => buildPaymentReceipt({ ...input, paymentId: 99999 }), /chưa có giao dịch/)
const escaped = paymentReceiptDocument(buildPaymentReceipt({ ...input, student: { ...student, name: '<script>alert(1)</script>' } }))
assert.ok(escaped.includes('&lt;script&gt;') && !escaped.includes('<script>'))
const unknown = buildPaymentReceipt({ ...input, payments: [{ ...payments[2], reconciliationStatus: null }] })
assert.equal(unknown.verified, 0)
assert.equal(unknown.unverified, 400000)
assert.ok(paymentReceiptDocument(unknown).includes('Chưa xác định đối soát'))
const historySource = fs.readFileSync(new URL('../src/components/Manager/components/HocPhi/LichSuThanhToan.jsx', import.meta.url), 'utf8')
assert.ok(!historySource.includes('window.print('))
assert.ok(historySource.includes('paymentId: recorded.payment_id'))

// Verify print isolation with a minimal DOM boundary: only the generated child
// document reaches print; the parent document can contain any other months/nav.
let printed = 0, parentPrinted = 0, frame
const originalDocument = globalThis.document
const originalWindow = globalThis.window
const originalTimeout = globalThis.setTimeout
const originalClear = globalThis.clearTimeout
globalThis.window = { print() { parentPrinted += 1 } }
globalThis.setTimeout = () => 1
globalThis.clearTimeout = () => {}
globalThis.document = {
  createElement(tag) {
    assert.equal(tag, 'iframe')
    frame = { style: {}, setAttribute() {}, remove() {}, contentWindow: { addEventListener() {}, focus() {}, print() { printed += 1 } } }
    return frame
  },
  body: { appendChild(element) { element.onload() } },
}
try {
  await printPaymentReceipt(justRecorded)
  assert.equal(printed, 1)
  assert.equal(parentPrinted, 0)
  assert.ok(frame.srcdoc.includes('PAY-SEP-LATE') && !frame.srcdoc.includes('PAY-SEP-EARLY'))
} finally {
  globalThis.document = originalDocument
  globalThis.window = originalWindow
  globalThis.setTimeout = originalTimeout
  globalThis.clearTimeout = originalClear
}
console.log('PASS: billing-month selection across three months, split/early/late payments, invoice/new-payment isolation, empty months, pending/unknown reconciliation, actual receipt refs, escaped template and isolated iframe printing.')
