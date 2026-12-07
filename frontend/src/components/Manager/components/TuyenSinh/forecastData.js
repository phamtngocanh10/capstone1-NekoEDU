export const METRICS = [
  { key: 'students', model: 'active_students', label: 'Quy mô học viên đang học', unit: 'học viên', color: '#147d87' },
  { key: 'revenue', model: 'revenue', label: 'Doanh thu', unit: 'đồng', color: '#1a6fc9' },
  { key: 'expense', model: 'expenses', label: 'Chi phí', unit: 'đồng', color: '#a16720' },
]

export const finiteNumber = (value) => typeof value === 'number' && Number.isFinite(value) ? value : null
export const monthKey = (value) => /^\d{4}-(0[1-9]|1[0-2])(?:$|-)/.test(String(value ?? '')) ? value.slice(0, 7) : null
export const monthLabel = (value) => monthKey(value)?.split('-').reverse().join('/') ?? '—'
export const dateLabel = (value) => /^\d{4}-\d{2}-\d{2}$/.test(String(value ?? '')) ? value.split('-').reverse().join('/') : '—'
export const formatNumber = (value, digits = 2) => finiteNumber(value) == null ? '—' : new Intl.NumberFormat('vi-VN', { maximumFractionDigits: digits }).format(value)
export const formatMoney = (value) => finiteNumber(value) == null ? '—' : `${formatNumber(value)} ₫`
export const methodLabel = (method) => ({ drift: 'Ngoại suy xu hướng', last: 'Giữ giá trị tháng cuối', mean_3: 'Trung bình 3 tháng', seasonal_12: 'Mùa vụ 12 tháng', ridge: 'Hồi quy Ridge', linear_trend: 'Hồi quy xu hướng' })[method] ?? method ?? 'Chưa có phương pháp'

export function buildOperationalForecast(data) {
  const source = data?.input_summary ?? {}
  const provenance = data?.model?.provenance ?? {}
  const sourceMatches = data?.source === 'USER_WORKBOOK'
    && provenance.source_type === 'provided_workbook'
    && typeof source.source_sha256 === 'string' && source.source_sha256.length === 64
    && source.source_sha256 === provenance.source_sha256
    && /^\d{4}-\d{2}-\d{2}$/.test(String(data.as_of ?? ''))
    && source.data_as_of === provenance.observation_end && data.as_of === source.data_as_of
  if (!sourceMatches) return { sourceMatches: false, source, observed: [], projected: [], quality: [] }

  const observedByMonth = new Map()
  const getRow = (map, month, status) => {
    if (!map.has(month)) map.set(month, { month, status, students: null, revenue: null, expense: null, profit: null })
    return map.get(month)
  }
  for (const item of data.history?.finance ?? []) {
    const month = monthKey(item.month)
    if (!month || month > data.as_of.slice(0, 7)) continue
    const row = getRow(observedByMonth, month, 'Ghi nhận')
    row.revenue = finiteNumber(item.revenue)
    row.expense = finiteNumber(item.expenses)
  }
  for (const item of data.history?.active_students ?? []) {
    const month = monthKey(item.month)
    if (!month || month > data.as_of.slice(0, 7)) continue
    getRow(observedByMonth, month, 'Ghi nhận').students = finiteNumber(item.value)
  }
  const observed = [...observedByMonth.values()].sort((a, b) => a.month.localeCompare(b.month))
  const lastMonth = observed.at(-1)?.month
  const projectedByMonth = new Map()
  for (const item of data.forecasts?.finance ?? []) {
    const month = monthKey(item.period)
    if (!lastMonth || !month || month <= lastMonth) continue
    const row = getRow(projectedByMonth, month, 'Dự phóng')
    row.revenue = finiteNumber(item.revenue)
    row.expense = finiteNumber(item.expense)
  }
  for (const item of data.forecasts?.active_students ?? []) {
    const month = monthKey(item.period)
    if (!lastMonth || !month || month <= lastMonth) continue
    getRow(projectedByMonth, month, 'Dự phóng').students = finiteNumber(item.value)
  }
  const projected = [...projectedByMonth.values()].sort((a, b) => a.month.localeCompare(b.month))
  for (const row of [...observed, ...projected]) {
    if (row.revenue != null && row.expense != null) row.profit = Math.round((row.revenue - row.expense) * 100) / 100
  }
  const quality = METRICS.map((metric) => {
    const model = data.model.models?.[metric.model] ?? {}
    const test = model.report?.test?.horizons ?? {}
    return { ...metric, method: model.method, h1: test['1'] ?? {}, h3: test['3'] ?? {}, split: model.report?.split ?? {} }
  })
  return { sourceMatches: true, source, observed, projected, quality }
}

// Quote text so source metadata cannot become a spreadsheet formula on export.
function csvCell(value) {
  if (value == null) return ''
  const text = typeof value === 'number' ? String(value) : String(value).replace(/^[\s]*[=+@-]/, "'$&")
  return `"${text.replaceAll('"', '""')}"`
}

export function operationalForecastCSV(data, view) {
  if (!view.sourceMatches) throw new Error('Chưa xác nhận được nguồn dự báo.')
  const rows = [
    ['BÁO CÁO DỰ BÁO VẬN HÀNH NEKO EDU'],
    ['Kỳ báo cáo đến', data.as_of],
    ['Lưu ý', 'Quy mô học viên đang học không phải tuyển sinh mới. Dự phóng chưa phải số thực tế.'],
    ['Phạm vi', 'Dự phóng tham khảo cho 3 tháng kế tiếp dựa trên lịch sử hoạt động thực tế của trung tâm.'],
    [], ['Tháng', 'Loại số liệu', 'Quy mô học viên', 'Doanh thu (VND)', 'Chi phí (VND)', 'Chênh lệch thu chi (VND)'],
    ...[...view.observed, ...view.projected].map((row) => [row.month, row.status === 'Dự phóng' ? 'Ước tính' : 'Thực tế', row.students, row.revenue, row.expense, row.profit]),
    [], ['Chỉ số vận hành', 'Phương pháp ước tính', 'Số kỳ đối chiếu 1 tháng', 'Độ lệch trung bình', 'Đơn vị', 'Độ chính xác ước tính (%)', 'Số kỳ đối chiếu 3 tháng'],
    ...view.quality.map((metric) => [metric.label, methodLabel(metric.method), finiteNumber(metric.h1.n), finiteNumber(metric.h1.mae), metric.unit,
      finiteNumber(metric.h1.wape) == null ? null : Math.max(0, Math.min(100, Math.round((100 - metric.h1.wape * 100) * 10) / 10)), finiteNumber(metric.h3.n)]),
  ]
  return '\uFEFF' + rows.map((row) => row.map(csvCell).join(',')).join('\r\n')
}
