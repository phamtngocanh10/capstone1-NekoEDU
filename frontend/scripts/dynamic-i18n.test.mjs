import assert from 'node:assert/strict'
import { before, after, test } from 'node:test'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { createServer } from 'vite'

let server, LanguageProvider, ManagerProvider, tabs, translateDynamic
const h = React.createElement
const visible = html => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim()
const reasons = [
  'Nghỉ học nhiều buổi liên tiếp, mất nhịp theo lớp', 'Trùng lịch học chính khóa / học thêm tại trường',
  'Gia đình chuyển chỗ ở xa trung tâm', 'Khó khăn cân đối học phí theo chu kỳ',
  'Chưa phù hợp tốc độ lớp hiện tại, tâm lý nản học', 'Lịch học trùng lịch trường chính khóa',
  'Khó khăn tài chính / Học phí', 'Chưa theo kịp tiến độ chương trình', 'Gia đình chuyển nơi ở',
  'Giảm hứng thú / Lý do cá nhân khác',
]
const fixture = {
  G: '#15803d', D: '#2563eb', A: '#b45309', B: '#0284c7', R: '#b91c1c',
  refresh: async () => {}, loading: false,
  DATA_STATUS: { ai_service_available: true, data_as_of: '2026-12-12', retention_target_percent: 70 },
  COURSE_SUMMARY: { predictedNew: 31, expectedReenroll: 35, recommendedClasses: 3 },
  COURSE_FORECAST: [{ name: 'KINDY', now: 40, rate: '87.5%', reenroll: 35, fresh: 31, pred: 66, classes: '3 lớp', classesCount: 3, trust: 'Cao' }],
  NEXT_COURSE_ACTIONS: [{ title: 'KINDY: chuẩn bị 3 lớp cho khóa tới (66 HV dự kiến)', why: 'Sĩ số hiện tại 40 HV · Dự báo 35 HV tái đăng ký (87.5%) + 31 HV mới.', label: 'Quản lý lớp', to: '/khoahoc', conf: 86 }],
  OVERVIEW_KPIS: [{ label: 'Tỉ lệ lấp đầy lớp hiện tại', value: '86%', accent: '#2563eb' }],
  FORECASTS: [{ tab: 'khoa', caption: 'Khóa tiếp theo', value: '66 học viên', delta: '35 tái ĐK + 31 HV mới', conf: 87 }, { tab: 'thang', caption: 'Tháng kế tiếp (01/2027)', value: '31 HV mới', delta: '3 tháng tới: 70 HV mới', conf: 86 }, { tab: 'nam', caption: '12 tháng tiếp theo', value: '312 HV mới', delta: 'WAPE 3M khóa: 11%', conf: 85 }],
  ENROLLMENT_HISTORY: [{ label: '12/2026', value: 35 }],
  REENROLL: [{ label: 'KINDY', value: 55, color: '#15803d' }],
  DROPOUT_TREND: [{ label: '12/2026', value: 4.5 }],
  SOURCES_CONVERSION: [], LEVELS_DEMAND: [], PROPOSALS: [], BASIS: [],
  MONTH_SUMMARY: { nextMonthLabel: '01/2027', nextMonthEnroll: 31, threeMonthSum: 70, predictedLeads: 80, conversionRatePct: 40 },
  MONTHS: [{ label: '01/2027', value: 31 }], BY_COURSE_T10: [{ label: 'KINDY', value: 31 }],
  WEEKS: [
    { w: 'Tuần 1', lead: 20, enroll: 8, act: 'Kích hoạt chiến dịch học thử & lọc danh sách lead mở từ tháng trước' },
    { w: 'Tuần 2', lead: 20, enroll: 8, act: 'Tổ chức kiểm tra đầu vào (Placement Test) & chốt ưu đãi đăng ký sớm' },
    { w: 'Tuần 3', lead: 20, enroll: 8, act: 'Chốt danh sách xếp lớp, phân bổ phòng học và trợ giảng theo ca' },
    { w: 'Tuần 4', lead: 20, enroll: 7, act: 'Hoàn tất thu phí nhập học & chăm sóc lead còn phân vân chuyển sang kỳ kế' },
  ],
  YEAR_SUMMARY: { totalNewStudents: 312, totalClassesRecommended: 16, mlWapePct: 11, projectedAnnualRevenueVnd: 2400000000 },
  YEAR: [{ label: '01/2027', value: 31 }],
  QUARTERS: [{ q: 'Quý 1 (2027-01 – 2027-03)', hv: 70, cls: '4 lớp', gv: '2 GV' }],
  STRATEGY: [
    { title: 'Điều phối mở lớp theo mùa vụ Tuyển sinh Hè & Tựu trường (tháng 6–9)', why: 'Chuỗi 84 tháng cho thấy đỉnh ghi danh rơi vào T6–T9; cần chuẩn bị phòng học & phân công giảng viên trước 4 tuần.', label: 'Xếp lịch & GV', to: '/lichphancong', conf: 86 },
    { title: 'Ưu tiên nguồn REFERRAL', why: 'Nguồn REFERRAL chuyển đổi 70% (7/10 lead đã có kết quả), cao hơn 50% của các nguồn còn lại (5/10).', label: 'Xem học viên', to: '/hocvien', conf: 88 },
    { title: 'Nhu cầu level KINDY đang tăng', why: 'Level KINDY có 30 lead mới trong 3 tháng 2026-09 đến 2026-11, tăng 50% so với 20 lead của 3 tháng 2026-06 đến 2026-08. Cân nhắc chuẩn bị lớp và giáo viên cho level này.', label: 'Xem học viên', to: '/hocvien', conf: 88 },
    { title: 'Dự báo ghi danh tăng đáng kể', why: 'Dự báo tháng 2027-01 là 30.0 học viên, tăng 10.0 so với trung bình 3 tháng gần nhất (20.0) (tăng 50%). Cân nhắc chuẩn bị thêm năng lực tiếp nhận và lớp học.', label: 'Xem học viên', to: '/hocvien', conf: 88 },
  ],
  AT_RISK_ENROLL: [{ id: 'HS001', name: 'Nam', cls: 'KID 1A', gpa: 6, rate: '75%', prob: 40, tip: 'Tư vấn sớm gói ưu đãi giữ chỗ & nhắc lịch đóng phí linh hoạt trước 2 tuần kết thúc khóa', reasons: ['lịch sử chậm đóng học phí (làm giảm khả năng tái đăng ký)'] }],
  summary: { retentionRate: 70, completed: 1000, reenrolled: 700, unregistered: 300, dropoutCount: 481, dropoutRisk: 1, dropoutRate: 5, resolved: 10 },
  REASONS: reasons.map((label, index) => ({ label, value: index + 1, color: '#2563eb' })),
  DROPOUT_BY_COURSE: [{ label: 'KINDY', value: 5 }],
  DROPOUT_RISK: [{ id: 'ml-HS001', name: 'Nam', level: 'Cao', probPct: 80, isMlOnly: true, why: 'Nguy cơ ước tính 80% · Chuyên cần 60% (<80%) · Vắng 3 buổi liên tiếp', recommendedAction: 'Liên hệ phụ huynh tháo gỡ vướng mắc học phí & sắp xếp buổi phụ đạo giữ nhịp học' }],
}
before(async () => {
  server = await createServer({ server: { middlewareMode: true, ws: false }, appType: 'custom', logLevel: 'error' })
  ;({ LanguageProvider } = await server.ssrLoadModule('/src/i18n/LanguageContext.jsx'))
  ;({ ManagerProvider } = await server.ssrLoadModule('/src/components/Manager/layout/ManagerContext.jsx'))
  ;({ translateDynamic } = await server.ssrLoadModule('/src/utils/translateDynamic.js'))
  tabs = await server.ssrLoadModule('/src/components/Manager/components/TuyenSinh/tabs.jsx')
})
after(async () => { await server?.close() })

test('all six admissions views translate populated API data and management actions without mutating it', () => {
  const original = JSON.stringify(fixture)
  const failures = []
  for (const name of ['TabTongQuan', 'TabKhoa', 'TabThang', 'TabNam', 'TabTaiDangKy', 'TabNghiHoc']) {
    const render = lang => renderToStaticMarkup(h(MemoryRouter, null, h(LanguageProvider, { initialLanguage: lang }, h(ManagerProvider, null, h(tabs[name], { data: fixture, onTab: () => {} })))))
    const english = visible(render('en'))
    const leftovers = english.match(/[^.!?·]*[À-ỹ][^.!?·]*/gu) ?? []
    if (leftovers.length) failures.push({ name, leftovers })
    assert.doesNotMatch(english, /\b(?:HV|GV)\b|\dtr\b|Fri–T9|Xem students|Quản lý classes/)
    assert.match(visible(render('vi')), /[À-ỹ]/u)
  }
  assert.deepEqual(failures, [], 'Untranslated system text')
  assert.equal(JSON.stringify(fixture), original)
})

test('dynamic translation matches complete sentences, formats units and keeps arbitrary user text intact', () => {
  assert.equal(translateDynamic('74.1tr', 'en'), '74.1M')
  assert.equal(translateDynamic('+213.9tr', 'en'), '+213.9M')
  assert.equal(translateDynamic('T6–T9', 'en'), 'Jun–Sep')
  assert.equal(translateDynamic('T2–T4 · 17:30', 'en'), 'Mon–Wed · 17:30')
  assert.equal(translateDynamic('Tuần 7/12 – 13/12/2026', 'en'), 'Week 7/12 – 13/12/2026')
  assert.equal(translateDynamic('481 ca', 'en'), '481 cases')
  assert.equal(translateDynamic('Bản ghi riêng của Nam chưa có trong từ điển', 'en'), 'Bản ghi riêng của Nam chưa có trong từ điển')
  assert.equal(translateDynamic('mất nhịp theo lớp và nội dung chưa có trong từ điển', 'en'), 'mất nhịp theo lớp và nội dung chưa có trong từ điển')
  assert.equal(translateDynamic('Quý 1 có nội dung riêng của người dùng', 'en'), 'Quý 1 có nội dung riêng của người dùng')
  for (const source of reasons) {
    assert.doesNotMatch(translateDynamic(source, 'en'), /[À-ỹ]/u)
    assert.equal(translateDynamic(source, 'vi'), source)
  }
  assert.equal(translateDynamic('KINDY của Nam: chuẩn bị 3 lớp cho khóa tới (65 HV dự kiến)', 'en'), 'KINDY của Nam: prepare 3 classes for the next cycle (65 projected students)')
})

test('annual plan renders four distinct English headers, quarter dates and teacher/class counts', () => {
  const html = renderToStaticMarkup(h(MemoryRouter, null, h(LanguageProvider, { initialLanguage: 'en' }, h(tabs.TabNam, { data: fixture }))))
  const headings = [...html.matchAll(/<th\b[^>]*>(.*?)<\/th>/gu)].map(match => visible(match[1]))
  assert.deepEqual(headings, ['Quarter', 'New students', 'New classes', 'Teachers'])
  assert.match(visible(html), /Q1 \(2027-01 – 2027-03\).*70.*4 classes.*2 teachers/u)
})

test('risk, role, availability and permission labels use complete business terms in both languages', () => {
  const cases = {
    'Cao': 'High', 'Trung bình': 'Medium', 'Thấp': 'Low',
    'Giảng viên': 'Teacher', 'Trợ giảng': 'Teaching Assistant',
    'Lecturer': 'Teacher', 'Lecturers (8)': 'Teachers (8)', 'Lecturer (1)': 'Teacher (1)',
    'Đã lưu phân quyền cho vai trò Lecturer': 'Permissions saved for role Teacher',
    'Chưa đăng nhập': 'Never signed in', 'Chưa có lớp': 'No assigned classes',
    'Tất cả học viên': 'All students', 'SĨ SỐ': 'ENROLLMENT',
    'Còn 8 chỗ': 'Open: 8',
    'Level quyền nhập điểm có thời hạn và duyệt điểm trợ giảng': 'Scoped time-limited grade entry and TA grade approval',
  }
  for (const [source, target] of Object.entries(cases)) assert.equal(translateDynamic(source, 'en'), target)
  for (const [source, target] of [['Lecturer', 'Teacher'], ['lecturers (8)', 'Teachers (8)'], ['Lecturer (1)', 'Teacher (1)'], ['LECTURER', 'LECTURER']]) {
    assert.equal(translateDynamic(source, 'vi'), target)
    assert.equal(translateDynamic(source, 'en'), target)
  }
  assert.equal(translateDynamic('Giảng viên', 'vi'), 'Giảng viên')
  assert.equal(translateDynamic('Level quyền nhập điểm có thời hạn và duyệt điểm trợ giảng', 'vi'), 'Cấp quyền nhập điểm có thời hạn và duyệt điểm trợ giảng')
  assert.equal(translateDynamic('Nam · Sắp khai giảng', 'en'), 'Nam · Upcoming')
})
