// Actual source contract + regression checks: no archive/seed data or SQL writes.
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { JSDOM } from 'jsdom'
import React, { act } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { createServer } from 'vite'
import { METRICS, buildOperationalForecast, operationalForecastCSV } from '../src/components/Manager/components/TuyenSinh/forecastData.js'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const bundle = JSON.parse(fs.readFileSync(path.join(root, '../ai/models/bundle.json'), 'utf8'))
const finance = JSON.parse(fs.readFileSync(path.join(root, '../ai/data/actual/finance_monthly.json'), 'utf8'))
const manifest = JSON.parse(fs.readFileSync(path.join(root, '../ai/data/actual/manifest.json'), 'utf8'))
const payload = {
  source: 'USER_WORKBOOK', as_of: manifest.observation_end, model: bundle,
  input_summary: { source_file: manifest.source_file, source_sha256: manifest.source_sha256, data_as_of: manifest.observation_end },
  history: { finance, active_students: finance.map((row) => ({ month: row.month, value: row.students })) },
  // Frozen server outputs for the verified workbook; never used by the app.
  forecasts: {
    active_students: [{ period: '2026-10-01', value: 418.8 }],
    finance: [{ period: '2026-10-01', revenue: 331315000, expense: 97213980 }],
    enrollment: [],
  }, limitations: ['Dự phóng chưa được xác nhận bằng số thực tế sau ngày chốt.'],
}
const view = buildOperationalForecast(payload)
assert.equal(view.sourceMatches, true)
assert.equal(view.observed.length, 13)
assert.equal(view.observed.at(-1).students, 387)
assert.equal(view.projected[0].students, 418.8)
assert.equal(view.projected[0].profit, 234101020)
assert.equal(view.projected[0].month, '2026-10')
assert.equal(view.quality[0].h1.n, 3)
assert.equal(view.quality[0].h3.n, 1)
assert.equal(view.quality[1].h1.wape, bundle.models.revenue.report.test.horizons['1'].wape)
for (const change of [
  { source: 'SEED' }, { as_of: '2026-11-30' }, { as_of: null },
  { input_summary: { ...payload.input_summary, source_sha256: '0'.repeat(64) } },
  { input_summary: { ...payload.input_summary, source_sha256: null } },
  { input_summary: { ...payload.input_summary, data_as_of: '2026-08-31' } },
  { model: { ...bundle, provenance: { ...bundle.provenance, source_type: 'archive' } } },
  { model: { ...bundle, provenance: { ...bundle.provenance, observation_end: '2026-08-31' } } },
]) {
  const rejected = buildOperationalForecast({ ...payload, ...change })
  assert.equal(rejected.sourceMatches, false)
  assert.deepEqual(rejected.projected, [])
}
const incomplete = structuredClone(payload)
incomplete.forecasts.active_students = []
incomplete.forecasts.finance[0].expense = null
const incompleteView = buildOperationalForecast(incomplete)
assert.equal(incompleteView.projected[0].students, null)
assert.equal(incompleteView.projected[0].profit, null)
assert.equal(incompleteView.projected[0].revenue, 331315000)
const zero = structuredClone(payload)
zero.forecasts.active_students[0].value = 0
zero.forecasts.finance[0] = { period: '2026-10-01', revenue: 0, expense: 1000 }
const zeroView = buildOperationalForecast(zero)
assert.equal(zeroView.projected[0].students, 0)
assert.equal(zeroView.projected[0].profit, -1000)
const stale = structuredClone(payload)
stale.forecasts.active_students[0].period = '2026-09-01'
assert.equal(buildOperationalForecast(stale).projected[0].students, null)
const invalid = structuredClone(payload)
invalid.forecasts.finance[0].revenue = Infinity
assert.equal(buildOperationalForecast(invalid).projected[0].revenue, null)
const csv = operationalForecastCSV(payload, view)
assert.ok(csv.startsWith('\uFEFF'))
assert.ok(csv.includes('331315000') && csv.includes('418.8') && csv.includes('Dự phóng'))
assert.ok(csv.includes('2026-09-30') && csv.includes('Độ lệch trung bình') && csv.includes('Độ chính xác ước tính (%)'))
assert.ok(!csv.includes(manifest.source_sha256) && !csv.includes(manifest.source_file))
assert.ok(!csv.includes('USER_WORKBOOK') && !csv.includes('SHA-256'))
const hostile = structuredClone(payload)
for (const filename of ['=HYPERLINK("example")', '\t=1+1']) {
  hostile.input_summary.source_file = filename
  assert.equal(operationalForecastCSV(hostile, buildOperationalForecast(hostile)), csv, 'Internal source filenames must not be exported')
}
for (const formula of ['=HYPERLINK("example")', '\t=1+1', '+SUM(1,1)', '@SUM(1,1)']) {
  const untrustedMethod = structuredClone(payload)
  untrustedMethod.model.models.revenue.method = formula
  const escaped = operationalForecastCSV(untrustedMethod, buildOperationalForecast(untrustedMethod))
  assert.ok(escaped.includes(`"'${formula.replaceAll('"', '""')}"`), 'Exported text must not execute as a spreadsheet formula')
}
assert.throws(() => operationalForecastCSV(payload, { sourceMatches: false }))

const server = await createServer({ root, server: { middlewareMode: true, ws: false }, appType: 'custom' })
try {
  const components = await server.ssrLoadModule('/src/components/Manager/components/TuyenSinh/OperationalForecast.jsx')
  const h = React.createElement
  const render = (component, props) => renderToStaticMarkup(h(MemoryRouter, null, h(component, props)))
  const html = render(components.OperationalForecastContent, { data: payload, onRefresh() {} })
  assert.ok(html.includes('Cách đọc dự báo') && html.includes('30/09/2026'))
  for (const internal of [manifest.source_file, manifest.source_sha256, 'USER_WORKBOOK', 'Dữ liệu trung tâm cung cấp']) {
    assert.ok(!html.includes(internal), `Customer forecast leaked ${internal}`)
  }
  assert.ok(html.includes('419 học viên') && html.includes('331.315.000'))
  assert.ok(html.includes('stroke-dasharray="7 5"') && html.includes('Ghi nhận') && html.includes('Dự phóng'))
  assert.ok(html.includes('bao gồm cả học viên cũ lẫn học viên mới ghi danh'))
  const mismatch = render(components.OperationalForecastContent, { data: { ...payload, source: 'SEED' }, onRefresh() {} })
  assert.ok(mismatch.includes('Chưa thể hiển thị dự báo') && mismatch.includes('Kiểm tra lại'))
  assert.ok(!mismatch.includes('<svg') && !mismatch.includes('331.315.000'))
  for (const metric of METRICS) {
    const chart = render(components.OperationalChart, { observed: zeroView.observed, projected: zeroView.projected, metric })
    assert.ok(!/NaN|Infinity/.test(chart))
    assert.ok(chart.includes('aria-labelledby') && chart.includes('<desc'))
  }
  const missing = render(components.OperationalChart, { observed: [], projected: [], metric: METRICS[0] })
  assert.ok(missing.includes('Chưa đủ số liệu') && !missing.includes('<svg'))

  const dom = new JSDOM('<main></main>', { url: 'http://localhost/tuyensinh/van-hanh' })
  const { window } = dom
  Object.assign(globalThis, { window, document: window.document, localStorage: window.localStorage, IS_REACT_ACT_ENVIRONMENT: true })
  const { createRoot } = await import('react-dom/client')
  const { LanguageProvider, useLanguage } = await server.ssrLoadModule('/src/i18n/LanguageContext.jsx')
  const root = createRoot(document.querySelector('main'))
  function ForecastReview({ data }) {
    const { setLanguage } = useLanguage()
    return h(React.Fragment, null,
      h('button', { onClick: () => setLanguage('en') }, 'EN'),
      h(components.OperationalForecastContent, { data, onRefresh() {} }))
  }
  function click(label) {
    const button = Array.from(document.querySelectorAll('button')).find((item) => item.textContent.trim() === label)
    assert.ok(button, `Missing button: ${label}`)
    return act(() => button.click())
  }
  try {
    const mount = (data) => act(() => root.render(h(MemoryRouter, null,
      h(LanguageProvider, { initialLanguage: 'vi' }, h(ForecastReview, { data })))))
    await mount(payload)
    await click('Cách đọc dự báo')
    const dialog = document.querySelector('[role="dialog"]')
    assert.match(dialog.textContent, /Dự báo trước đây sát thực tế đến đâu\?/)
    assert.match(dialog.textContent, /07\/2026–09\/2026/)
    for (const value of ['10 học viên', '24,5 triệu đồng', '2,4 triệu đồng']) {
      assert.ok(dialog.textContent.includes(value))
    }
    assert.doesNotMatch(dialog.textContent, /WAPE|MAE|±|%/)
    await click('EN')
    assert.match(dialog.textContent, /How close were past forecasts\?/)
    assert.match(dialog.textContent, /24\.5 million VND/)
    assert.match(dialog.textContent, /approving major expenses/)
    assert.doesNotMatch(dialog.textContent, /[À-ỹ]/u)

    const noComparison = structuredClone(payload)
    noComparison.model.models.revenue.report.test.horizons['1'].mae = null
    await mount(noComparison)
    assert.match(dialog.textContent, /too little data to measure the difference/)
  } finally {
    await act(() => root.unmount())
    window.close()
  }
  console.log('PASS: operational forecast source guards, CSV, chart and manager review in VI and EN.')
} finally {
  await server.close()
}
