// Render the real admissions data and empty states without browser automation.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createServer } from 'vite';

const frontend = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const report = JSON.parse(fs.readFileSync(path.join(frontend, '../backend/.local-backups/admissions-display-check.json'), 'utf8'));
const server = await createServer({ root: frontend, server: { middlewareMode: true, ws: false }, appType: 'custom' });
try {
  const charts = await server.ssrLoadModule('/src/components/Manager/components/TuyenSinh/charts.jsx');
  const parts = await server.ssrLoadModule('/src/components/Manager/components/TuyenSinh/parts.jsx');
  const render = (component, props) => renderToStaticMarkup(React.createElement(component, props));
  const history = render(charts.VBars, { items: report.enrollment_history });
  for (const month of report.enrollment_history) assert.ok(history.includes(month.label));
  for (const [component, props] of [
    [charts.HBars, { items: [], emptyMessage: report.data_status.retention_reason }],
    [charts.LineChart, { points: [], emptyMessage: report.data_status.dropout_history_reason }],
    [charts.VBars, { items: [], emptyMessage: report.data_status.forecast_reason }],
    [charts.Donut, { segments: [], emptyMessage: report.data_status.retention_reason }],
  ]) {
    const html = render(component, props);
    assert.ok(html.includes(props.emptyMessage));
    assert.ok(!html.includes('<svg'));
  }
  const zeroLine = render(charts.LineChart, { points: [{ label: '01/2026', value: 0 }], min: 0, max: 0 });
  assert.ok(!/NaN|Infinity/.test(history + zeroLine));
  const banner = render(parts.AdmissionsStatus, { data: { DATA_STATUS: report.data_status } });
  assert.ok(banner.includes('lịch sử ghi danh') && banner.includes('30/09/2026'));
  assert.ok(!banner.includes(report.data_status.forecast_reason), 'Customer banner must explain missing history without exposing import-file wording');
  for (const internal of [report.data_status.source_file, report.data_status.source_sha256, 'Dữ liệu trung tâm cung cấp', 'USER_WORKBOOK']) {
    assert.ok(!banner.includes(internal), `Customer banner leaked ${internal}`);
  }
  const loading = render(parts.AdmissionsStatus, { data: { loading: true } });
  assert.ok(loading.includes('Đang tải dữ liệu tuyển sinh'));
  const errorBanner = render(parts.AdmissionsStatus, { data: { error: 'API unavailable' } });
  assert.ok(errorBanner.includes('API unavailable') && errorBanner.includes('Thử lại'));
  console.log('PASS: recorded monthly bars, four explained empty states, zero-valued chart, customer availability banner without import metadata, loading and API error states.');
} finally {
  await server.close();
}
