import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

let server, presentation, translate, LanguageProvider, FinancialAiPanelContent
before(async () => {
  server = await createServer({ server: { middlewareMode: true, ws: false }, appType: 'custom', logLevel: 'error' })
  presentation = await server.ssrLoadModule('/src/components/Manager/components/ThuChi/financialPresentation.js')
  ;({ translate } = await server.ssrLoadModule('/src/i18n/translate.js'))
  ;({ LanguageProvider } = await server.ssrLoadModule('/src/i18n/LanguageContext.jsx'))
  ;({ FinancialAiPanelContent } = await server.ssrLoadModule('/src/components/Manager/components/ThuChi/FinancialAiPanel.jsx'))
})
after(async () => { await server?.close() })

const copyFor = language => presentation.createFinancialCopy(language, (key, fallback, variables) => translate(language, key, fallback, variables))
const freeze = value => {
  if (value && typeof value === 'object') { Object.values(value).forEach(freeze); Object.freeze(value) }
  return value
}
function sample() {
  return freeze({
    available: true,
    summary: { period: '2026-12', financial_health_score: 88.5 },
    forecast: {
      model_name: 'voting_ridge_poisson_histgb_3_1_1', forecast_month: '2027-01',
      predicted_revenue_vnd: 378000000, predicted_expenses_vnd: 379200000, predicted_net_income_vnd: -1200000,
      predicted_expense_ratio_pct: 100.32, risk_adjusted_revenue_vnd: 360082800,
      lower_bound_revenue_vnd: 358400000, upper_bound_revenue_vnd: 397700000,
      risk_assessment: { level: 'RED', action_required: 'Theo dõi sát sao các chi phí phát sinh' },
      cross_module_drivers: { total_risk_haircut_pct: 4.74, active_students: 389, ai02_predicted_new_students: 40,
        ai02_retention_rate_pct: 82.4, ai02_monthly_dropout_attrition_pct: 1.2, ai01_tuition_overdue_rate_pct: 5.5, ai01_bad_debt_provision_pct: 0.49 },
      horizon_forecasts: [{ forecast_month: '2027-01', predicted_revenue_vnd: 378000000, predicted_expenses_vnd: 379200000,
        predicted_net_income_vnd: -1200000, risk_adjusted_revenue_vnd: 360082800, lower_bound_revenue_vnd: 358400000, upper_bound_revenue_vnd: 397700000 }],
    },
    warnings: [{ alert_id: 'WARN-DEBT-2026-12', category: 'Công nợ học phí', level: 'HIGH',
      message: 'Tổng công nợ học phí chu kỳ tháng 2026-12 đạt 12,500,000 VNĐ (7.5% doanh thu)',
      impact_metric: 'Công nợ còn tồn: 12,500,000 VNĐ', recommended_action: 'Gửi thông báo nhắc phí tự động và yêu cầu giáo viên chủ nhiệm hỗ trợ liên hệ', reviewState: 'accepted' }],
    trends: [{ month: '2026-12', revenue_vnd: 350000000, expenses_vnd: 270000000, net_income_vnd: 80000000, expense_ratio_pct: 77.14 }],
    sqlReconciliation: { verifiedCollectedVnd: 350000000, pendingVerificationVnd: 12000000, overdueDebtVnd: 12500000 },
  })
}
function render(data, language) {
  return renderToStaticMarkup(React.createElement(LanguageProvider, { initialLanguage: language }, React.createElement(FinancialAiPanelContent, { data })))
}

test('risk allowance is an unsigned, localized magnitude, while genuine losses keep their sign', () => {
  const vi = copyFor('vi'), en = copyFor('en')
  assert.equal(vi.allowance(4.74), '4,74%')
  assert.equal(en.allowance(4.74), '4.74%')
  assert.equal(vi.allowance(-4.74), '4,74%')
  assert.equal(vi.allowance(0), '0,00%')
  assert.equal(vi.allowance(null), '—')
  assert.equal(vi.allowance('invalid'), '—')
  assert.equal(vi.percent(0.49), '0,49%')
  assert.equal(vi.money(-1200000), '-1.200.000đ')
  assert.equal(en.money(-1200000), '-1,200,000 VND')
})

test('management explanations preserve exact revenue ranges and use the supplied allowance in both languages', () => {
  const { forecast } = sample()
  const vi = presentation.financialTechItems(forecast, forecast.cross_module_drivers, 358372227, 397679159, copyFor('vi'))
  const en = presentation.financialTechItems(forecast, forecast.cross_module_drivers, 358372227, 397679159, copyFor('en'))
  assert.equal(vi[0].value, 'Phân tích tổng hợp lịch sử thu chi & xu hướng ghi danh')
  assert.equal(vi[0].hint, 'Đối chiếu dữ liệu thu chi 7 năm của trung tâm kết hợp với sĩ số đang học và lượng học viên mới dự kiến để hạn chế sai lệch theo mùa.')
  assert.equal(vi[1].value, 'Ước tính chi phí cố định & quỹ lương theo các kỳ đã chốt sổ')
  assert.equal(vi[1].hint, 'Tổng hợp chi phí thuê mặt bằng, vận hành định kỳ và lương giảng dạy dựa trên mức chi thực tế của các tháng trước.')
  assert.equal(vi[2].value, '358.372.227đ – 397.679.159đ')
  assert.equal(en[2].value, '358,372,227 VND – 397,679,159 VND')
  assert.equal(vi[2].hint, 'Trong điều kiện vận hành bình thường, doanh thu thực tế kỳ tới nhiều khả năng sẽ nằm trong khoảng này.')
  assert.equal(vi[4].value, '4,74%')
  assert.equal(en[4].value, '4.74%')
  assert.match(vi[4].hint, /trừ trước 4,74% vào doanh thu dự kiến/)
  assert.match(en[4].hint, /4\.74% is deducted from projected revenue/)
  assert.doesNotMatch(vi[4].value, /[-−~∼]/)
  assert.doesNotMatch(JSON.stringify(vi), /voting_ridge|Voting Ensemble|Ridge|OOS|hồi quy|thuật toán/)
  assert.doesNotMatch(JSON.stringify(en), /[À-ỹ]/)
  const changed = presentation.financialTechItems(forecast, { ...forecast.cross_module_drivers, total_risk_haircut_pct: 7.25 }, null, null, copyFor('vi'))
  assert.equal(changed[4].value, '7,25%')
  assert.match(changed[4].hint, /trừ trước 7,25%/)
  assert.doesNotMatch(changed[4].hint, /4[.,]74/)
})

test('full forecast panel renders VI/EN including chart, interval, warnings and actions without mutating the response', () => {
  const data = sample(), original = JSON.stringify(data)
  const vi = render(data, 'vi'), en = render(data, 'en')
  assert.match(vi, /Biên độ dự báo \(tin cậy 80%\): 358,4tr – 397,7tr/)
  assert.match(vi, /Mức dự phòng rủi ro: 4,74%/)
  assert.doesNotMatch(vi, /[−~-]4[.,]74%|Khoảng 80%:/)
  assert.match(vi, /12\.500\.000đ/)
  assert.match(vi, /7,5%/)
  assert.match(en, /Revenue &amp; Cash Flow Forecast/)
  assert.match(en, /Forecast interval \(80% confidence\): 358\.4M VND – 397\.7M VND/)
  assert.match(en, /Risk allowance: 4\.74%/)
  assert.match(en, /Technical details/)
  assert.match(en, /Suggested action/)
  assert.match(en, /-1,200,000 VND/)
  assert.doesNotMatch(en.replace(/<[^>]*>/g, ''), /[À-ỹ]|financial\./)
  assert.equal(JSON.stringify(data), original)
  assert.equal(data.forecast.cross_module_drivers.total_risk_haircut_pct, 4.74)
  assert.equal(data.warnings[0].reviewState, 'accepted')
})

test('missing ranges remain empty and internal fallback is described without claiming a live model', () => {
  const copy = copyFor('en')
  const items = presentation.financialTechItems({ model_name: 'SQL Fallback' }, {}, null, null, copy)
  assert.equal(items[0].value, 'Internal cashbook estimate')
  assert.equal(items[2].value, 'Calculating')
  assert.equal(items[2].hint, undefined)
  assert.equal(items[4].value, '—')
  assert.match(items[4].hint, /No cash flow risk allowance/)
  assert.doesNotMatch(JSON.stringify(items), /Voting Ensemble|Ridge OOS/)
  const html = render({ available: false, forecast: { model_name: 'SQL Fallback', forecast_month: 'Dự phòng SQL' }, summary: {} }, 'en')
  assert.match(html, /Internal figures/)
  assert.doesNotMatch(html, /confidence\):|Estimated accuracy/)
})
