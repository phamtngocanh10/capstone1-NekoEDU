import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { financialMonthSelection, placeFinancialTooltip } from '../src/components/Manager/components/ThuChi/financialChartInteraction.js'

let server, createFinancialCopy, translate, LanguageProvider, FinancialTrendChart, FinancialTrendTooltipContent
before(async () => {
  server = await createServer({ server: { middlewareMode: true, ws: false }, appType: 'custom', logLevel: 'error' })
  ;({ createFinancialCopy } = await server.ssrLoadModule('/src/components/Manager/components/ThuChi/financialPresentation.js'))
  ;({ translate } = await server.ssrLoadModule('/src/i18n/translate.js'))
  ;({ LanguageProvider } = await server.ssrLoadModule('/src/i18n/LanguageContext.jsx'))
  ;({ FinancialTrendChart } = await server.ssrLoadModule('/src/components/Manager/components/ThuChi/FinancialAiPanel.jsx'))
  ;({ FinancialTrendTooltipContent } = await server.ssrLoadModule('/src/components/Manager/components/ThuChi/FinancialTrendTooltip.jsx'))
})
after(async () => { await server?.close() })

const copyFor = language => createFinancialCopy(language, (key, fallback, variables) => translate(language, key, fallback, variables))
const month = Object.freeze({ month: '2026-09', revenue_vnd: 350000000, expenses_vnd: 270000000, net_income_vnd: 80000000, expense_ratio_pct: 77.14 })
const render = (component, props, language) => renderToStaticMarkup(React.createElement(LanguageProvider, { initialLanguage: language }, React.createElement(component, props)))

test('hover follows the whole month and late leave events do not clear a newly selected month', () => {
  const firstAnchor = {}, lastAnchor = {}
  const first = Object.freeze(financialMonthSelection(null, { type: 'hover', index: 0, anchor: firstAnchor }))
  assert.equal(first.anchor, firstAnchor)
  const last = financialMonthSelection(first, { type: 'hover', index: 5, anchor: lastAnchor })
  assert.equal(last.index, 5)
  assert.equal(last.anchor, lastAnchor)
  assert.equal(financialMonthSelection(last, { type: 'leave', index: 0 }), last)
  assert.equal(financialMonthSelection(last, { type: 'leave', index: 5 }), null)
})

test('touch/click pins details, a second tap or dismissal closes them, and keyboard focus works', () => {
  const pinned = Object.freeze(financialMonthSelection(null, { type: 'toggle', index: 2, anchor: {} }))
  assert.equal(pinned.mode, 'pinned')
  for (const type of ['hover', 'leave', 'focus', 'blur']) {
    assert.equal(financialMonthSelection(pinned, { type, index: 2 }), pinned)
  }
  assert.equal(financialMonthSelection(pinned, { type: 'toggle', index: 2 }), null)
  assert.equal(financialMonthSelection(pinned, { type: 'dismiss' }), null)
  const focused = financialMonthSelection(null, { type: 'focus', index: 1, anchor: {} })
  assert.equal(focused.mode, 'focus')
  assert.equal(financialMonthSelection(focused, { type: 'blur', index: 1 }), null)
})

test('tooltip stays inside both viewport edges and moves beside or below a month near the top', () => {
  const viewport = { width: 1000, height: 700 }, tooltip = { width: 320, height: 185 }
  const first = placeFinancialTooltip({ left: 5, right: 95, top: 350, bottom: 575 }, tooltip, viewport)
  const last = placeFinancialTooltip({ left: 905, right: 995, top: 350, bottom: 575 }, tooltip, viewport)
  assert.equal(first.left, 12)
  assert.equal(last.left + tooltip.width, viewport.width - 12)
  assert.ok(first.top + tooltip.height < 350)
  const beside = placeFinancialTooltip({ left: 10, right: 110, top: 5, bottom: 230 }, tooltip, viewport)
  assert.ok(beside.left > 110)
  const narrow = { width: 360, height: 640 }
  const below = placeFinancialTooltip({ left: 100, right: 140, top: 5, bottom: 180 }, tooltip, narrow)
  assert.ok(below.top > 180)
  assert.ok(below.left >= 12 && below.left + tooltip.width <= narrow.width - 12)
  assert.ok(below.top >= 12 && below.top + tooltip.height <= narrow.height - 12)
  assert.equal(below.visible, true)
  assert.equal(placeFinancialTooltip({ left: 50, right: 150, top: -250, bottom: -25 }, tooltip, viewport).visible, false)
})

test('tooltip shows all localized labels, full VND amounts and the supplied monthly ratio without mutating data', () => {
  const original = JSON.stringify(month)
  const vi = render(FinancialTrendTooltipContent, { id: 'details', item: month, copy: copyFor('vi') }, 'vi')
  const en = render(FinancialTrendTooltipContent, { id: 'details', item: month, copy: copyFor('en') }, 'en')
  for (const value of ['Tháng 09/2026', 'Doanh thu', 'Chi phí', 'Lợi nhuận ròng', 'Tỷ lệ Chi / Thu', '350.000.000 VNĐ', '270.000.000 VNĐ', '80.000.000 VNĐ', '77,14%']) assert.ok(vi.includes(value), value)
  for (const value of ['Month 09/2026', 'Revenue', 'Expenses', 'Net profit', 'Expense / income ratio', '350,000,000 VND', '270,000,000 VND', '80,000,000 VND', '77.14%']) assert.ok(en.includes(value), value)
  for (const html of [vi, en]) {
    assert.match(html, /role="tooltip"/)
    for (const color of ['#1a6fc9', '#d97706', '#0d9488']) assert.ok(html.includes(color))
    assert.equal((html.match(/financial-trend-tooltip__dot/g) || []).length, 3)
    assert.doesNotMatch(html, /financial\.chart\./)
  }
  assert.equal(JSON.stringify(month), original)
})

test('real losses keep their sign and missing amounts stay empty instead of displaying zero', () => {
  const item = { ...month, revenue_vnd: null, expenses_vnd: '', net_income_vnd: -1200000, expense_ratio_pct: null }
  const vi = render(FinancialTrendTooltipContent, { item, copy: copyFor('vi') }, 'vi')
  const en = render(FinancialTrendTooltipContent, { item, copy: copyFor('en') }, 'en')
  assert.match(vi, /-1\.200\.000 VNĐ/)
  assert.match(en, /-1,200,000 VND/)
  assert.equal((vi.match(/<dd>—<\/dd>/g) || []).length, 3)
  assert.doesNotMatch(vi, /— VNĐ|<dd>0 VNĐ<\/dd>|NaN/)
})

test('every month has a full-height, contiguous interaction target with keyboard and screen-reader support', () => {
  const trends = Object.freeze(Array.from({ length: 6 }, (_, index) => Object.freeze({ ...month, month: `2026-${String(index + 4).padStart(2, '0')}` })))
  const html = render(FinancialTrendChart, { trends }, 'vi')
  assert.equal((html.match(/data-financial-month=/g) || []).length, 6)
  assert.equal((html.match(/role="button"/g) || []).length, 6)
  assert.equal((html.match(/tabindex="0"/g) || []).length, 6)
  for (const item of trends) assert.ok(html.includes(`data-financial-month="${item.month}"`))
  const [width, height] = html.match(/viewBox="0 0 ([\d.]+) ([\d.]+)"/).slice(1).map(Number)
  const areas = [...html.matchAll(/<rect class="financial-trend__hit-area"([^>]*)>/g)].map(([, attributes]) => Object.fromEntries([...attributes.matchAll(/\b(x|y|width|height)="([\d.]+)"/g)].map(([, key, value]) => [key, Number(value)])))
  assert.equal(areas.length, trends.length)
  for (const [index, area] of areas.entries()) {
    assert.equal(area.y, 0)
    assert.equal(area.height, height)
    assert.ok(area.width > width / 10)
    if (index > 0) assert.equal(area.x, areas[index - 1].x + areas[index - 1].width)
  }
  assert.doesNotMatch(html, /<title>/)
  assert.equal(render(FinancialTrendChart, { trends: [] }, 'vi'), '')
})
