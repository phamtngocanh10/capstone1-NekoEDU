import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import fs from 'node:fs'
import React from 'react'
import * as runtime from 'react/jsx-runtime'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter, Link } from 'react-router-dom'
import { createServer } from 'vite'

let server, language, translate
before(async () => {
  server = await createServer({ server: { middlewareMode: true, ws: false }, appType: 'custom', logLevel: 'error' })
  language = await server.ssrLoadModule('/src/i18n/LanguageContext.jsx')
  translate = await server.ssrLoadModule('/src/i18n/translate.js')
})
after(async () => { await server?.close(); delete globalThis.localStorage })

function render(child, initialLanguage = 'en') {
  return renderToStaticMarkup(React.createElement(MemoryRouter, null,
    React.createElement(language.LanguageProvider, { initialLanguage }, child)))
}
function visible(html) { return html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ') }

test('both dictionaries have matching entries and preserve interpolation variables', () => {
  const read = locale => fs.readFileSync(new URL(`../src/locales/${locale}.json`, import.meta.url), 'utf8')
  const vi = JSON.parse(read('vi')), en = JSON.parse(read('en'))
  assert.deepEqual(Object.keys(vi).sort(), Object.keys(en).sort())
  for (const locale of ['vi', 'en']) {
    const keys = [...read(locale).matchAll(/^  ("(?:[^"\\]|\\.)*"):/gm)].map(match => JSON.parse(match[1]))
    assert.equal(keys.length, new Set(keys).size, `Duplicate ${locale} keys`)
  }
  for (const key of Object.keys(vi)) {
    assert.equal(typeof en[key], 'string', key)
    assert.deepEqual([...vi[key].matchAll(/\{(\w+)\}/g)].map(m => m[1]).sort(), [...en[key].matchAll(/\{(\w+)\}/g)].map(m => m[1]).sort(), key)
  }
})

test('login, links and all separate role sidebars render in English', async () => {
  const { default: Login } = await server.ssrLoadModule('/src/pages/LoginPage.jsx')
  const html = render(React.createElement(Login))
  assert.match(html, /Sign in/)
  assert.match(html, /Forgot password\?/)
  assert.match(html, /Enter your username or email/)
  assert.match(visible(html), /\bTeacher\b/)
  assert.doesNotMatch(visible(html), /\bLecturers?\b/i)
  assert.doesNotMatch(visible(html), /[À-ỹ]/)
  for (const file of ['Manager/layout/Sidebar', 'Lecturer/layout/thanhben', 'StudentParent/layout/ThanhBen']) {
    const { default: Sidebar } = await server.ssrLoadModule(`/src/components/${file}.jsx`)
    const markup = render(React.createElement(Sidebar))
    assert.doesNotMatch(visible(markup), /[À-ỹ]/, file)
    assert.match(markup, /NEKO EDU/)
    assert.doesNotMatch(visible(markup), /\bLecturers?\b/i, file)
  }
  const { MENU_ITEMS } = await server.ssrLoadModule('/src/components/TeachingAssistant/layout/danhMucMenu.js')
  for (const item of MENU_ITEMS) assert.doesNotMatch(translate.translateDisplay('en', item.label), /[À-ỹ]/)
})

test('translated forms retain their original values, identifiers, links and callbacks', async () => {
  const { jsx, jsxs, Fragment } = runtime
  const { SelectField, RadioChips, DayToggles } = await server.ssrLoadModule('/src/common/ui/Fields.jsx')
  const calls = []
  const change = value => calls.push(value)
  const original = Object.freeze({ status: 'Đang học', role: 'Manager', day_of_week: 'T2', note: 'Đã xác nhận' })
  const field = jsx(SelectField, { label: 'Trạng thái', value: original.status, onChange: change, options: ['Đang học', 'Quá hạn'] })
  assert.equal(field.props.value, original.status)
  assert.equal(field.props.onChange, change)
  function Form() {
    const { t } = language.useLanguage()
    return jsxs('form', { children: [
    field,
    jsx('select', { name: 'status', defaultValue: 'Đã xác nhận', children: jsx('option', { value: 'Đã xác nhận', children: t('Đã xác nhận') }) }),
    jsx('select', { name: 'month', defaultValue: 'Tháng 12', children: jsx('option', { value: 'Tháng 12', children: t('Tháng {0}', undefined, { 0: 12 }) }) }),
    jsx(RadioChips, { label: 'Giới tính', value: 'Nam', onChange: change, options: ['Nam', 'Nữ'] }),
    jsx(DayToggles, { value: ['T2'], onChange: change }),
    jsx('input', { name: 'note', defaultValue: original.note, placeholder: t('Thêm ghi chú…') }),
    jsx(Link, { to: '/hocvien?q=Đang%20học', children: t('Học viên') }),
    jsxs(Fragment, { children: [t('Lưu'), ' / ', t('Hủy')] }),
  ] })
  }
  const html = render(React.createElement(Form))
  assert.match(html, /value="Đang học" selected="">Studying/)
  assert.match(html, /value="Đã xác nhận" selected="">Confirmed/)
  assert.match(html, /value="Tháng 12" selected="">Month 12/)
  assert.match(html, /name="note"[^>]*value="Đã xác nhận"/)
  assert.match(html, /href="\/hocvien\?q=Đang%20học"/)
  assert.match(html, />Mon<|>Mon /)
  assert.match(visible(html), /Save \/ Cancel/)
  assert.deepEqual(calls, [])
  assert.equal(JSON.stringify(original), '{"status":"Đang học","role":"Manager","day_of_week":"T2","note":"Đã xác nhận"}')
})

test('unknown keys fall back, AI templates translate, user content can opt out', () => {
  assert.equal(translate.translate('en', 'missing.key', 'Bản gốc tiếng Việt'), 'Bản gốc tiếng Việt')
  assert.equal(translate.translate('en', 'Đang học'), 'Studying')
  assert.equal(translate.translate('en', 'grading.closed'), 'Closed')
  assert.equal(translate.translate('en', 'Đã đóng'), 'Paid')
  assert.equal(translate.translateDisplay('en', 'Học viên: Nam'), 'Student: Nam')
  assert.equal(translate.translateDisplay('en', 'Độ chính xác thực tế đạt 95% (sai số 5%) · Hoạt động ổn định'), 'Actual accuracy 95% (error 5%) · Operating normally')
  const { jsx } = runtime
  const html = render(jsx('div', { translate: 'no', children: jsx('strong', { children: 'Nam' }) }))
  assert.match(html, />Nam<\/strong>/)
  assert.doesNotMatch(html, /Male/)
})

test('identity fields in shared profile cards and tables preserve personal names', async () => {
  const { InfoGrid } = await server.ssrLoadModule('/src/common/ui/Misc.jsx')
  const { default: DataTable } = await server.ssrLoadModule('/src/common/ui/DataTable.jsx')
  const { jsxs, Fragment } = runtime
  const html = render(jsxs(Fragment, { children: [
    React.createElement(InfoGrid, { items: [{ label: 'Họ và tên', value: 'Nam' }, { label: 'Giới tính', value: 'Nam' }] }),
    React.createElement(DataTable, { columns: [{ key: 'name', label: 'Học viên' }, { key: 'status', label: 'Trạng thái' }], rows: [{ id: 1, name: 'Nam', status: 'Đang học' }] }),
  ] }))
  assert.match(html, />Nam<\/dd>/)
  assert.match(html, />Male<\/dd>/)
  assert.match(html, />Nam<\/td>/)
  assert.match(html, />Studying<\/td>/)
})

test('saved language initializes the provider and invalid or blocked storage defaults to Vietnamese', async () => {
  const { default: Toggle } = await server.ssrLoadModule('/src/i18n/LanguageToggle.jsx')
  globalThis.localStorage = { getItem: key => key === language.LANGUAGE_STORAGE_KEY ? 'en' : null }
  const withStoredLanguage = () => renderToStaticMarkup(React.createElement(language.LanguageProvider, null, React.createElement(Toggle)))
  assert.match(withStoredLanguage(), /lang="en"[^>]*aria-pressed="true"/)
  globalThis.localStorage = { getItem: () => 'invalid' }
  assert.match(withStoredLanguage(), /lang="vi"[^>]*aria-pressed="true"/)
  globalThis.localStorage = { getItem: () => { throw new Error('blocked') } }
  assert.match(withStoredLanguage(), /lang="vi"[^>]*aria-pressed="true"/)
})

test('person and class options retain names while placeholder and status options translate', async () => {
  const { SelectField } = await server.ssrLoadModule('/src/common/ui/Fields.jsx')
  const options = Object.freeze([
    Object.freeze({ value: 'staff-17', label: 'Nam', translate: false }),
    Object.freeze({ value: 'staff-18', label: 'Sáng', translate: false }),
  ])
  const html = render(React.createElement(SelectField, {
    label: 'Giáo viên', options, defaultValue: 'staff-17', placeholder: 'Chọn giảng viên',
  }))
  assert.match(html, /Choose teacher|Select teacher/)
  assert.match(html, /value="staff-17"[^>]*>Nam<\/option>/)
  assert.match(html, /value="staff-18"[^>]*>Sáng<\/option>/)
  assert.doesNotMatch(html, /Male|Morning|translateOptions/)
  const classes = render(React.createElement(SelectField, { options: ['Nam'], translateOptions: false, defaultValue: 'Nam' }))
  assert.match(classes, /value="Nam"[^>]*>Nam<\/option>/)
  assert.equal(options[0].value, 'staff-17')
})

test('compound schedules and lowercased required-field labels translate without altering codes', () => {
  assert.equal(translate.translateDisplay('en', 'T2-T4-T6 · 17:30'), 'Mon-Wed-Fri · 17:30')
  assert.equal(translate.translateDisplay('en', 'T7–CN'), 'Sat–Sun')
  assert.equal(translate.translateDisplay('en', 'T2_CODE'), 'T2_CODE')
  assert.equal(translate.translateDisplay('en', 'Vui lòng chọn lớp học'), 'Please select class')
  assert.equal(translate.translateDisplay('en', 'Học viên: Sáng'), 'Student: Sáng')
})

test('shared lecturer, assistant and family UI translate metadata and preserve learner/course names', async () => {
  const { BangDuLieu } = await server.ssrLoadModule('/src/components/Lecturer/components/dungchung/dungchung.jsx')
  const { EmptyState } = await server.ssrLoadModule('/src/components/TeachingAssistant/components/shared/DungChung.jsx')
  const { default: ReviewForm } = await server.ssrLoadModule('/src/components/StudentParent/components/PhanHoiDanhGia/BieuMauDanhGia.jsx')
  const content = React.createElement(React.Fragment, null,
    React.createElement(BangDuLieu, { headings: ['Lớp học', 'Học viên', 'Trạng thái'] }, React.createElement('tr', null, React.createElement('td', null, 'Nam'))),
    React.createElement(EmptyState, { title: 'Chưa có dữ liệu', description: 'Thử tìm bằng một từ khóa khác.' }),
    React.createElement(ReviewForm, { enrolledCourses: [{ ma: 'CLASS-1', ten: 'Thông báo' }], student: { ten: 'Nam' }, submitReview: () => {}, notify: () => {} }),
  )
  const html = render(content), text = visible(html)
  assert.match(text, /Class.*Student.*Status/)
  assert.match(text, /Teaching quality/i)
  assert.match(text, /Facilities/i)
  assert.match(text, /Submit review/i)
  assert.match(html, /value="CLASS-1"[^>]*>Thông báo<\/option>/)
  assert.match(text, /Nam/)
  assert.doesNotMatch(text.replaceAll('Thông báo', ''), /[À-ỹ]/u)
  assert.match(visible(render(content, 'vi')), /Chất lượng giảng dạy/)
})

test('payment receipt follows VI/EN and preserves scoped transactions, amounts and escaped data', async () => {
  const { buildPaymentReceipt, paymentReceiptDocument } = await server.ssrLoadModule('/src/components/Manager/components/HocPhi/paymentReceipt.js')
  const source = {
    student: { id: 'HS001', name: 'Nam <script>alert(1)</script>', className: 'Học Code' },
    invoices: [{ backendId: 1, id: 'HD001', billingMonth: '2026-12', className: 'Học Code', item: 'Tuition' },
      { backendId: 2, id: 'HD002', billingMonth: '2027-01', className: 'Future class', item: 'Tuition' }],
    payments: [{ id: 10, invoice_id: 1, amount: 750000, method: 'BANK_TRANSFER', paid_at: '2026-12-12', reconciliationStatus: 'VERIFIED', receipt_no: 'PT001' },
      { id: 11, invoice_id: 1, amount: 250000, method: 'CASH', paid_at: '2026-12-13', reconciliationStatus: 'PENDING' },
      { id: 12, invoice_id: 2, amount: 500000, method: 'CASH', paid_at: '2026-12-14', reconciliationStatus: 'VERIFIED' }],
    month: '2026-12',
  }
  const original = JSON.stringify(source)
  const receipt = buildPaymentReceipt(source)
  const vi = paymentReceiptDocument(receipt, 'vi'), en = paymentReceiptDocument(receipt, 'en')
  assert.match(vi, /lang="vi"/)
  assert.match(vi, /Tháng học phí:/)
  assert.match(en, /lang="en"/)
  assert.match(en, /Tuition month:/)
  assert.match(en, /2 transactions for the selected tuition period/)
  assert.match(en, /Bank transfer|Bank Transfer/)
  assert.match(en, /Pending reconciliation/)
  assert.match(en, /1,000,000 VND/)
  assert.match(en, /Nam &lt;script&gt;alert\(1\)&lt;\/script&gt;/)
  assert.doesNotMatch(en, /<script>|HD002|Future class/)
  assert.equal(receipt.total, 1000000)
  assert.equal(receipt.transactions.length, 2)
  assert.equal(receipt.transactions[0].method, 'BANK_TRANSFER')
  assert.equal(JSON.stringify(source), original)
  const single = paymentReceiptDocument(buildPaymentReceipt({ ...source, paymentId: 10 }), 'en')
  assert.match(single, /1 transaction for the selected tuition period/)
  assert.doesNotMatch(single, /1 transactions/)
})
