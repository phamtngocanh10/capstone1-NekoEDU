// Isolated rendering only. This fixture exercises historical import annotations;
// it is never loaded by the product or written to the application database.
import assert from 'node:assert/strict'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { createServer } from 'vite'
import { presentResult, resultComment, resultTitle } from '../src/components/StudentParent/components/shared/ketQuaHienThi.js'

const originalComment = 'Đạt; Cần luyện phát âm'
const importedComment = `${originalComment}; nguồn KQ0001; nhập Excel, không có người ghi gốc`
assert.equal(resultComment(importedComment), originalComment)
assert.equal(resultComment(null), '')
assert.equal(resultComment('Chưa đạt'), 'Chưa đạt')
for (const teachingComment of ['Cần đọc thêm nguồn tài liệu; ôn bài mỗi ngày.', 'Đạt; nguồn KQ1; ghi nhận bởi giảng viên']) {
  assert.equal(resultComment(teachingComment), teachingComment)
}
assert.equal(resultTitle('Kiểm tra tháng 9 (mô phỏng) — Phonics'), 'Kiểm tra tháng 9 — Phonics')
assert.equal(resultTitle('Kiểm tra (lần 2)'), 'Kiểm tra (lần 2)')

const student = { ma: 'student-1', maSo: 'HS001', ten: 'Học viên kiểm thử' }
const result = { ma: 'result-1', maHocVien: student.ma, maKhoa: 'class-1', tieuDe: 'Kiểm tra tháng 9 (mô phỏng) — Phonics', ngay: '2026-09-24', diemTong: 0, thangDiem: 10, nhanXet: importedComment, kyNang: [], goiY: [], hang: 5, siSo: 20 }
assert.equal(presentResult(result).nhanXet, originalComment)
assert.equal(result.nhanXet, importedComment, 'Presentation must not rewrite the stored record')
const data = { taiKhoan: { ten: student.ten }, maHocVien: student.ma, hocVien: [student],
  khoaHoc: [{ ma: 'class-1', ten: 'Kindy A', giangVien: 'Giảng viên' }],
  ghiDanh: [{ maHocVien: student.ma, maKhoa: 'class-1', trangThai: 'dangHoc' }],
  ketQua: [result], diemDanh: [], lichHoc: [], hoaDon: [], thongBao: [], taiLieu: [], danhGia: [] }
globalThis.__GRADE_CUSTOMER_TEST__ = { data, student, enrolledCourses: data.khoaHoc, invoices: [], notifications: [],
  notify() {}, selectStudent() {}, refreshData: async () => {}, clearToast() {}, toastMessage: '' }

const server = await createServer({ server: { middlewareMode: true, ws: false }, appType: 'custom',
  plugins: [{ name: 'grade-customer-render-context', enforce: 'pre', load(id) {
    if (id.replaceAll('\\', '/').endsWith('/StudentParent/layout/NguCanhHocVien.jsx')) {
      return 'export function useStudentParent(){return globalThis.__GRADE_CUSTOMER_TEST__} export function StudentParentProvider({children}){return children}'
    }
  } }],
})
function render(Page, route, pattern) {
  return renderToStaticMarkup(React.createElement(MemoryRouter, { initialEntries: [route] },
    React.createElement(Routes, null, React.createElement(Route, { path: pattern, element: React.createElement(Page) }))))
}
try {
  const cases = [
    ['TrangChu/index.jsx', '/student/trangchu', '/student/trangchu'],
    ['DiemDanhKetQua/index.jsx', '/student/ketqua', '/student/ketqua'],
    ['DiemDanhKetQua/ChiTietKetQua.jsx', '/student/ketqua/result-1', '/student/ketqua/:maKetQua'],
  ]
  for (const [module, route, pattern] of cases) {
    const { default: Page } = await server.ssrLoadModule(`/src/components/StudentParent/components/${module}`)
    const html = render(Page, route, pattern)
    assert.ok(html.includes(originalComment), `Recorded outcome/comment missing at ${route}`)
    assert.ok(html.includes('0.0'), `Real zero score missing at ${route}`)
    assert.ok(html.includes('10'), `Original score scale missing at ${route}`)
    assert.ok(!/nguồn KQ|nhập Excel|người ghi gốc|mô phỏng|NaN|Hạng /.test(html), `Internal annotation or unnecessary rank leaked at ${route}`)
    assert.ok(!html.includes('Thang điểm kỹ năng 0–9'), `Skill scale invented without skill results at ${route}`)
  }
  const { default: Layout } = await server.ssrLoadModule('/src/components/StudentParent/layout/BoCucHocVien.jsx')
  const shell = render(Layout, '/student/trangchu', '/student/trangchu')
  assert.ok(!shell.includes('sp-sample-label') && !shell.includes('sp-note-banner'), 'Redundant annotation/banner must be absent')
  assert.ok(!shell.includes('Đổi học viên'), 'Single-student accounts do not need a selector')
  assert.ok(shell.includes('Làm mới thông tin'), 'Refresh remains available')
  data.hocVien.push({ ma: 'student-2', maSo: 'HS002', ten: 'Học viên thứ hai' })
  assert.ok(render(Layout, '/student/trangchu', '/student/trangchu').includes('Đổi học viên'), 'Multi-student accounts keep their selector')
  console.log('PASS: home, grade list and grade details preserve real scores, scales, outcomes/comments; no import annotation, empty skill scale or rank; customer header retains refresh and conditional student selection.')
} finally {
  delete globalThis.__GRADE_CUSTOMER_TEST__
  await server.close()
}
