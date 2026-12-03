// Isolated rendering fixtures only; no API requests or database writes.
import assert from 'node:assert/strict'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { createServer } from 'vite'

const description = 'Luyện đọc với nguồn tài liệu giảng viên đã chọn.'
const comment = 'Cần đọc thêm nguồn tài liệu đã gửi; làm bài đầy đủ.'
const student = { ma: 'student-1', maSo: 'HS001', ten: 'Học viên kiểm thử' }
const course = { ma: 'class-1', ten: 'Khóa học có mô tả', moTa: description, nhom: 'KID', hocPhi: 1000000,
  soBuoi: 8, siSo: 5, sucChua: 15, thuHoc: [2, 4], gioBatDau: '17:00', gioKetThuc: '18:30' }
const data = { khoaHoc: [course, { ...course, ma: 'class-2', ten: 'Khóa học chưa có mô tả', moTa: '' }],
  ghiDanh: [], taiLieu: [], lichHoc: [], diemDanh: [], ketQua: [{ ma: 'result-1', maHocVien: student.ma,
    maKhoa: course.ma, tieuDe: 'Kiểm tra tháng 9', ngay: '2026-09-24', diemTong: 8, thangDiem: 10,
    nhanXet: comment, kyNang: [], goiY: [] }] }
globalThis.__CUSTOMER_COPY_TEST__ = { data, student, enrolledCourses: [], notify() {} }
globalThis.__CUSTOMER_COPY_ACADEMIC__ = { classes: [], catalog: { courses: [], rooms: [], staff: [] },
  courses: [{ id: 'kid', name: 'Nhóm có mô tả', desc: description, classes: 1, students: 5 },
    { id: 'kindy', name: 'Nhóm chưa có mô tả', desc: '', classes: 1, students: 5 }] }
globalThis.__CUSTOMER_COPY_GRADES__ = { data: { classes: [{ id: 'class-1', name: 'KID 1' }], grade: {
  rows: [], source_results: { items: [{ id: 'result-1', student_name: student.ten, student_code: student.maSo,
    assessment_name: 'Kiểm tra tháng 9', skill: 'Phonics', score: 8, score_max: 10, comment }] } } }, reload() {} }

const server = await createServer({ server: { middlewareMode: true, ws: false }, appType: 'custom',
  plugins: [{ name: 'customer-copy-render-context', enforce: 'pre', load(id) {
    const path = id.replaceAll('\\', '/')
    if (path.endsWith('/StudentParent/layout/NguCanhHocVien.jsx'))
      return 'export function useStudentParent(){return globalThis.__CUSTOMER_COPY_TEST__}'
    if (path.endsWith('/Manager/layout/ManagerContext.jsx'))
      return 'export function useManager(){return {notify(){}}} export function usePageHeader(){}'
    if (path.endsWith('/Manager/components/KhoaHoc/data.js'))
      return 'export const academicStore={use(){return globalThis.__CUSTOMER_COPY_ACADEMIC__}}; export function apiError(){}; export function loadAcademic(){}; export const FILTERS=[]; export const STATUS={}; export const TIME_SLOTS=[]; export function matchStatus(){return true}'
    if (path.endsWith('/Lecturer/components/dungchung/dungchung.jsx'))
      return 'export function useDuLieu(){return globalThis.__CUSTOMER_COPY_GRADES__} export function DangTai(){return null}'
  } }],
})
function render(Page, route, pattern = route) {
  return renderToStaticMarkup(React.createElement(MemoryRouter, { initialEntries: [route] },
    React.createElement(Routes, null, React.createElement(Route, { path: pattern, element: React.createElement(Page) }))))
}
try {
  const cases = [
    ['StudentParent/components/TaiLieu/index.jsx', '/student/tailieu', 'Tài liệu của lớp'],
    ['StudentParent/components/KhoaHocCuaToi/index.jsx', '/student/khoahoc', 'Khóa học có thể đăng ký thêm'],
    ['StudentParent/components/LichHoc/index.jsx', '/student/lichhoc', 'Buổi học sắp tới'],
    ['StudentParent/components/DiemDanhKetQua/index.jsx', '/student/ketqua', 'Lịch sử kiểm tra &amp; nhận xét'],
    ['Manager/components/KhoaHoc/index.jsx', '/khoahoc', 'Tạo lớp mới'],
    ['Manager/components/DiemDanh/BangDiemLop.jsx', '/diemdanh/lop/class-1', 'Mở bảng nhập điểm mới', '/diemdanh/lop/:classId'],
  ]
  for (const [module, route, retained, pattern] of cases) {
    const { default: Page } = await server.ssrLoadModule(`/src/components/${module}`)
    const html = render(Page, route, pattern)
    assert.ok(html.includes(retained), `Functional content missing at ${route}`)
    assert.ok(!/nội dung minh họa|chinh phục tiếng Anh|Chuẩn bị sẵn sàng|Đi học đều và luyện tập|Bảng điểm từ file/.test(html), `Redundant copy at ${route}`)
    if (route === '/student/khoahoc' || route === '/khoahoc') {
      assert.ok(html.includes(description), `Genuine course description missing at ${route}`)
      assert.ok(!/<(?:p|small)><\/(?:p|small)>/.test(html), `Blank course description at ${route}`)
    }
    if (route === '/student/khoahoc') {
      assert.equal((html.match(/Học phí chuẩn \/ 8 buổi/g) ?? []).length, data.khoaHoc.length, 'Every catalog fee must identify its standard eight-session basis')
      assert.equal((html.match(/1\.000\.000/g) ?? []).length, data.khoaHoc.length, 'Recorded standard fees must remain visible')
    }
    if (route === '/student/ketqua' || route.startsWith('/diemdanh/lop/'))
      assert.ok(html.includes(comment), `Ordinary teaching comment missing at ${route}`)
    if (route === '/student/tailieu') assert.ok(html.includes('Tài liệu của những khóa học đang theo học sẽ xuất hiện tại đây.'))
  }
  const { MENU } = await server.ssrLoadModule('/src/components/Manager/layout/menu.js')
  assert.equal(MENU.find(({ path }) => path === '/tuyensinh').subtitle, 'Dự báo và đề xuất tuyển sinh')
  console.log('PASS: six customer/Manager pages retain real descriptions, teaching comments and controls; stale demo copy, generic encouragement and empty descriptions are absent.')
} finally {
  delete globalThis.__CUSTOMER_COPY_TEST__
  delete globalThis.__CUSTOMER_COPY_ACADEMIC__
  delete globalThis.__CUSTOMER_COPY_GRADES__
  await server.close()
}
