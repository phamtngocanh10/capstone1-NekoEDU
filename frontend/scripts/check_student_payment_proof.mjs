import assert from 'node:assert/strict'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { MAX_PROOF_SIZE, paymentRequestProof, preparePaymentProof, transferNote } from '../src/components/StudentParent/components/HocPhiHoaDon/paymentProof.js'

// Small genuine image fixtures; no API calls, account creation or payment requests.
const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO5+jS8AAAAASUVORK5CYII=', 'base64')
const file = new File([png], 'anh-chuyen-khoan.png', { type: 'image/png' })
const proof = await preparePaymentProof(file)
assert.deepEqual(proof, { name: file.name, mime: 'image/png', content: png.toString('base64') })
assert.ok(!proof.content.startsWith('data:'), 'API expects raw base64')
assert.equal(paymentRequestProof('chuyenKhoan', proof), proof)
assert.equal(paymentRequestProof('tienMat', proof), undefined, 'Cash must never attach an old transfer image')
assert.throws(() => paymentRequestProof('chuyenKhoan', null), /tải ảnh chuyển khoản/)
await assert.rejects(preparePaymentProof(new File([], 'empty.png', { type: 'image/png' })), /chọn ảnh/)
await assert.rejects(preparePaymentProof(new File(['not an image'], 'fake.png', { type: 'image/png' })), /không phải ảnh hợp lệ/)
await assert.rejects(preparePaymentProof(new File([png], 'renamed.jpg', { type: 'image/jpeg' })), /không phải ảnh hợp lệ/)
await assert.rejects(preparePaymentProof(new File(['<svg/>'], 'image.svg', { type: 'image/svg+xml' })), /JPG, PNG hoặc WebP/)
let readOversizedFile = false
await assert.rejects(preparePaymentProof({ name: 'large.png', type: 'image/png', size: MAX_PROOF_SIZE + 1,
  arrayBuffer() { readOversizedFile = true; throw new Error('Should not read oversized bytes') } }), /5 MB/)
assert.equal(readOversizedFile, false)
assert.equal(transferNote({ tieuDe: 'HD-202609-HS001' }, { maSo: 'HS001' }), 'HD-202609-HS001 HS001')
assert.equal(transferNote({ tieuDe: 'HD-202609-HS001' }, null), 'HD-202609-HS001')
const server = await createServer({ server: { middlewareMode: true, ws: false }, appType: 'custom',
  plugins: [{ name: 'payment-modal-isolated-render', enforce: 'pre', load(id) {
    const path = id.replaceAll('\\', '/')
    if (path.endsWith('/StudentParent/components/shared/DungChung.jsx')) {
      return 'import React from "react"; export function Dialog({title,children}){return React.createElement("section",{"aria-label":title},children)}'
    }
    if (path.endsWith('/StudentParent/layout/NguCanhHocVien.jsx')) {
      return 'export function useStudentParent(){return globalThis.__PAYMENT_MODAL_TEST__}'
    }
  } }],
})
try {
  globalThis.__PAYMENT_MODAL_TEST__ = {
    data: { khoaHoc: [{ ma: '7', ten: 'Kindy A' }], paymentAccount: {
      bankName: 'Techcombank', accountNumber: '2413012005', accountHolder: 'PHAM THI NGOC ANH',
      qrImagePath: '/student-portal/payment-account/qr',
    } }, student: { maSo: 'HS001' }, notify() {}, payInvoice() { throw new Error('No mutation is permitted') },
  }
  const { default: PaymentRequestModal } = await server.ssrLoadModule('/src/components/StudentParent/components/HocPhiHoaDon/ThanhToanMau.jsx')
  const invoice = { ma: '91', maKhoa: '7', tieuDe: 'HD-202609-HS001', conLai: 1000000, hanThanhToan: '2026-09-08' }
  const html = renderToStaticMarkup(React.createElement(PaymentRequestModal, { invoice, onClose() {} }))
  for (const value of ['Techcombank', '2413012005', 'PHAM THI NGOC ANH', 'HD-202609-HS001 HS001', 'type="file"', 'aria-required="true"', 'image/png,image/jpeg,image/webp']) {
    assert.ok(html.includes(value), `Payment instructions missing: ${value}`)
  }
  assert.ok(!/nguồn|Nekoedudulieu|USER_WORKBOOK|liên hệ trung tâm để nhận thông tin chuyển khoản/i.test(html))
  const pending = renderToStaticMarkup(React.createElement(PaymentRequestModal, { invoice: { ...invoice, yeuCauThanhToan: { id: '8' } }, onClose() {} }))
  assert.match(pending, /Hóa đơn đang có yêu cầu chờ xác nhận/)
  assert.match(pending, /type="submit"[^>]*disabled=""/)
  console.log('PASS: transfer proof payload, required bank image, size/type/signature validation, cash omission, customer bank instructions and pending-request guard; no API mutations.')
} finally {
  delete globalThis.__PAYMENT_MODAL_TEST__
  await server.close()
}
