// Render the group's restored pages with account-scoped API data supplied on stdin.
// The provider is replaced only in this isolated Vite test server. No mutations run.
import assert from 'node:assert/strict'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { createServer } from 'vite'

let input = ''
for await (const chunk of process.stdin) input += chunk
const data = JSON.parse(input)
assert.ok(data.hocVien?.length, 'An actual account must have at least one linked student')
const student = data.hocVien.find((s) => s.ma === data.maHocVien) ?? data.hocVien[0]
globalThis.__STUDENT_UI_TEST__ = {
  data: { ...data, maHocVien: student.ma }, student,
  enrolledCourses: data.khoaHoc.filter((c) => data.ghiDanh.some((e) => e.maHocVien === student.ma && e.maKhoa === c.ma && e.trangThai === 'dangHoc')),
  invoices: data.hoaDon.filter((i) => i.maHocVien === student.ma),
  notifications: data.thongBao.filter((n) => (!n.maHocVien || n.maHocVien === student.ma) && (!n.maHocVienDuocNhan || n.maHocVienDuocNhan.includes(student.ma))),
  notify() {}, clearToast() {}, toastMessage: '', selectStudent() {},
  refreshData: async () => {}, markNotificationRead: async () => {}, markAllNotificationsRead: async () => {},
}
const server = await createServer({ server: { middlewareMode: true, ws: false }, appType: 'custom',
  plugins: [{ name: 'original-student-ui-render-fixture', enforce: 'pre', load(id) {
    if (id.replaceAll('\\', '/').endsWith('/StudentParent/layout/NguCanhHocVien.jsx')) {
      return 'export function useStudentParent(){return globalThis.__STUDENT_UI_TEST__} export function StudentParentProvider({children}){return children}'
    }
  } }],
})
try {
  const { getNextOutstandingInvoice, getInvoiceAmounts, getInvoiceTitle } = await server.ssrLoadModule('/src/components/StudentParent/data/xuLyDuLieu.js')
  const { formatCurrency } = await server.ssrLoadModule('/src/components/StudentParent/components/shared/tienIch.js')
  const nextInvoice = getNextOutstandingInvoice(globalThis.__STUDENT_UI_TEST__.invoices, student.ma)
  const { default: Layout } = await server.ssrLoadModule('/src/components/StudentParent/layout/BoCucHocVien.jsx')
  const pages = [
    ['trangchu', 'TrangChu'], ['khoahoc', 'KhoaHocCuaToi'], ['lichhoc', 'LichHoc'], ['tailieu', 'TaiLieu'],
    ['ketqua', 'DiemDanhKetQua'], ['hocphi', 'HocPhiHoaDon'], ['thongbao', 'ThongBao'], ['danhgia', 'PhanHoiDanhGia'],
    ['thongtincanhan', 'ThongTinCaNhan'],
  ]
  if (data.hoaDon.length) pages.push([`hocphi/${data.hoaDon[0].ma}`, 'HocPhiHoaDon/ChiTietHoaDon.jsx'])
  if (data.ketQua.length) pages.push([`ketqua/${data.ketQua[0].ma}`, 'DiemDanhKetQua/ChiTietKetQua.jsx'])
  if (data.thongBao.length) pages.push([`thongbao/${data.thongBao[0].ma}`, 'ThongBao/ChiTietThongBao.jsx'])
  let rendered = 0
  for (const [route, module] of pages) {
    const { default: Page } = await server.ssrLoadModule(`/src/components/StudentParent/components/${module}${module.endsWith('.jsx') ? '' : '/index.jsx'}`)
    const param = route.startsWith('hocphi/') ? 'hocphi/:maHoaDon' : route.startsWith('ketqua/') ? 'ketqua/:maKetQua'
      : route.startsWith('thongbao/') ? 'thongbao/:maThongBao' : route
    const html = renderToStaticMarkup(React.createElement(MemoryRouter, { initialEntries: [`/student/${route}`] },
      React.createElement(Routes, null, React.createElement(Route, { path: '/student', element: React.createElement(Layout) },
        React.createElement(Route, { path: param, element: React.createElement(Page) })))))
    assert.ok(html.includes('app-shell sp-shell'), `Group layout missing at ${route}`)
    for (const menu of ['trangchu', 'khoahoc', 'lichhoc', 'tailieu', 'ketqua', 'hocphi', 'thongbao', 'danhgia']) {
      assert.ok(html.includes(`/student/${menu}`), `Original menu ${menu} missing at ${route}`)
    }
    assert.ok(!html.includes('sp-portal'), 'Superseded three-tab portal must not be routed')
    assert.ok(!/Nekoedudulieu|USER_WORKBOOK|PHIẾU ĐIỂM MẪU|NaN/.test(html), `Internal/sample text or bad numeric value at ${route}`)
    assert.ok(!/HoaDon_HocPhi|DanhSachLop_LichHoc|Nguồn BH\d+/.test(html), `Import bookkeeping visible at ${route}`)
    if (nextInvoice && (route === 'trangchu' || route === 'hocphi')) {
      const cardClass = route === 'trangchu' ? 'sp-home-invoice' : 'sp-fees-hero'
      const cardStart = html.indexOf(cardClass)
      assert.ok(cardStart >= 0, `${route} must contain its tuition card`)
      const card = html.slice(cardStart, html.indexOf(route === 'trangchu' ? '</div>' : '</section>', cardStart))
      const amount = getInvoiceAmounts(nextInvoice)
      assert.ok(card.includes(getInvoiceTitle(nextInvoice)), `${route} must select the oldest outstanding month`)
      assert.ok(card.includes(nextInvoice.tieuDe), `${route} must select the same invoice code`)
      assert.ok(card.includes(formatCurrency(amount.remaining)), `${route} must show the actual remaining amount`)
      if (amount.discount > 0) {
        assert.ok(card.includes(`Giảm trừ: ${formatCurrency(amount.discount)}`), `${route} must show the recorded deduction`)
        assert.ok(card.includes(`Học phí gốc: ${formatCurrency(amount.base)}`), `${route} must show the base charge`)
      }
    }
    rendered += 1
  }
  console.log(`PASS: ${rendered} original Student/Parent pages rendered with account-scoped live data; original shell/eight menu links retained, no replacement portal or import banner.`)
  console.log('PASS: home and tuition select the same oldest outstanding invoice and show recorded base/deduction/remaining amounts.')
} finally {
  delete globalThis.__STUDENT_UI_TEST__
  await server.close()
}
