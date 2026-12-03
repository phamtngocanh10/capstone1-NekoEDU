import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { isOperationalRecord, normalizeAdmissionsData } from '../src/api/dataProvenance.js'
import { STATUS, canCollectPayment, collectableInvoices, hasPendingReconciliation } from '../src/components/Manager/components/HocPhi/data.js'

// Ensure old seeded alerts cannot reappear beside the user's imported records.
for (const source of ['SEED', 'system_seed', 'demo', 'MOCK_DATA', 'sample', 'synthetic']) {
  assert.equal(isOperationalRecord({ source }), false, source)
}
assert.equal(isOperationalRecord({ is_seed: true }), false)
assert.equal(isOperationalRecord({ source: 'USER_WORKBOOK' }), true)
assert.equal(isOperationalRecord({ source: 'ACTUAL_SHEET' }), true)
assert.equal(isOperationalRecord({ id: 1 }), true)
const data = normalizeAdmissionsData({
  PROPOSALS: [{ id: 1, source: 'SEED' }, { id: 2, source: 'USER_WORKBOOK' }],
  REENROLL: null,
}, { PROPOSALS: [], REENROLL: [], summary: {} })
assert.deepEqual(data.PROPOSALS.map((item) => item.id), [2])
assert.deepEqual(data.REENROLL, [])

const pendingPaid = { id: 'A', status: 'pending', reconciliationStatus: 'PENDING', paid: 1000000, balance: 0 }
const pendingPartial = { id: 'B', status: 'pending', reconciliationStatus: 'PENDING', paid: 600000, balance: 400000 }
assert.equal(STATUS.pending.label, 'Chờ đối soát')
assert.equal(hasPendingReconciliation(pendingPaid), true)
assert.deepEqual(collectableInvoices([pendingPaid, pendingPartial]).map((item) => item.id), ['B'])
assert.equal(canCollectPayment(pendingPaid, 1000000), false)
assert.equal(canCollectPayment(pendingPartial, 400000), true)
assert.equal(canCollectPayment(pendingPartial, 400001), false)
assert.equal(canCollectPayment(pendingPartial, 0), false)

const frontend = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const server = await createServer({ root: frontend, server: { middlewareMode: true, ws: false }, appType: 'custom' })
try {
  const parts = await server.ssrLoadModule('/src/components/Manager/components/TuyenSinh/parts.jsx')
  const snapshot = await server.ssrLoadModule('/src/common/DataSourceNotice.jsx')
  const render = (component, props) => renderToStaticMarkup(React.createElement(component, props))
  assert.equal(render(parts.RetentionTarget, {}), '')
  assert.equal(render(parts.RetentionTarget, { value: NaN }), '')
  assert.ok(render(parts.RetentionTarget, { value: 75 }).includes('75%'))
  const banner = render(parts.AdmissionsStatus, { data: { DATA_STATUS: {
    source_label: 'Dữ liệu trung tâm cung cấp', source_file: 'Nekoedudulieu.xlsx',
    source_sha256: 'a'.repeat(64), real_data_only: true,
    data_as_of: '2026-09-30', enrollment_months: 0, completed_enrollments: 0,
    forecast_reason: 'Chưa đủ lịch sử tuyển sinh', published_scopes: [],
  } } })
  assert.ok(banner.includes('30/09/2026') && banner.includes('lịch sử ghi danh'))
  for (const internal of ['Nekoedudulieu.xlsx', 'a'.repeat(64), 'Dữ liệu trung tâm cung cấp', 'USER_WORKBOOK']) {
    assert.ok(!banner.includes(internal), `Customer admissions banner leaked ${internal}`)
  }
  assert.ok(parts.retentionEmptyMessage().includes('ngày hoàn thành khóa'))
  assert.ok(parts.dropoutEmptyMessage().includes('bảo lưu hoặc chuyển lớp'))
  const sourceBanner = render(snapshot.default, { source: {
    source: 'USER_WORKBOOK', source_label: 'Dữ liệu trung tâm cung cấp',
    source_file: 'Nekoedudulieu.xlsx', data_as_of: '2026-09-30',
  } })
  assert.equal(sourceBanner, '', 'Import audit metadata must not render on customer pages')
  const grades = await server.ssrLoadModule('/src/components/Manager/components/DiemDanh/SourceGradeResults.jsx')
  const sourceGrades = render(grades.default, { sourceFile: 'Nekoedudulieu.xlsx', dataAsOf: '2026-09-30', className: 'KID 1', items: [
    { id: 'score-1', student_code: 'HS001', student_name: 'Học sinh', assessment_name: 'Kiểm tra', skill: 'Phonics', score: 8.5, score_max: 10, test_date: '2026-09-24', published_at: '2026-09-25' },
    { id: 'score-2', student_code: 'HS001', student_name: 'Học sinh', assessment_name: 'Kiểm tra', skill: 'Vocabulary', score: 0, score_max: 10, test_date: '2026-09-24', published_at: '2026-09-25' },
  ] })
  assert.ok(sourceGrades.includes('Phonics') && sourceGrades.includes('Vocabulary'))
  assert.ok(sourceGrades.includes('8.5 / 10') && sourceGrades.includes('0 / 10'))
  assert.ok(sourceGrades.includes('Kết quả đánh giá') && sourceGrades.includes('Điểm đạt') && sourceGrades.includes('Nhận xét'))
  assert.ok(!sourceGrades.includes('Chỉ đọc') && !sourceGrades.includes('giữ nguyên thang điểm'))
  for (const internal of ['Nekoedudulieu.xlsx', '30/09/2026', 'Dữ liệu trung tâm cung cấp', 'USER_WORKBOOK']) {
    assert.ok(!sourceGrades.includes(internal), `Customer grades leaked ${internal}`)
  }
  const draftModule = await server.ssrLoadModule('/src/components/Manager/components/HocPhi/TuitionPolicyDraft.jsx')
  const draft = JSON.parse(fs.readFileSync(path.join(frontend, '../backend/config/tuition_policy.draft.json'), 'utf8'))
  const draftHTML = render(draftModule.TuitionPolicyDraftContent, { policy: draft })
  assert.ok(draftHTML.includes('chưa áp dụng') && draftHTML.includes('1.000.000'))
  assert.ok(draftHTML.includes('có phép và không phép') && draftHTML.includes('khấu trừ chu kỳ tiếp theo'))
  assert.ok(draftHTML.includes('học phí sau ưu đãi') && draftHTML.includes('chưa tự điều chỉnh hóa đơn'))
  for (const unsafe of [{ ...draft, status: 'ACTIVE' }, { ...draft, effective_from: '2026-09-01' }, { ...draft, automatic_application: true }]) {
    const refused = render(draftModule.TuitionPolicyDraftContent, { policy: unsafe })
    assert.ok(refused.includes('Cần kiểm tra trạng thái cấu hình học phí') && !refused.includes('Xem đầy đủ quy định'))
  }
  console.log('PASS: seeded records excluded internally, customer pages omit import metadata, real grades preserve zero and score scales, pending receipts/duplicate guard and non-activating tuition draft display.')
} finally {
  await server.close()
}
