import { useEffect, useId, useState } from 'react'
import { Download, RefreshCw } from 'lucide-react'
import { Btn, Card, CardHead, Chip, DataTable, MiniStat, Notice } from '../../../../common/ui'
import { getOperationalForecast } from '../../../../api/ai'
import { operationError } from '../../../../api/finance'
import { ChartEmpty } from './charts'
import { METRICS, buildOperationalForecast, dateLabel, finiteNumber, formatMoney, formatNumber, methodLabel, monthLabel, operationalForecastCSV } from './forecastData'

function nextMonth(month) {
  const [year, number] = month.split('-').map(Number)
  return number === 12 ? `${year + 1}-01` : `${year}-${String(number + 1).padStart(2, '0')}`
}

export function OperationalChart({ observed, projected, metric }) {
  const id = useId()
  const rows = [...observed, ...projected]
  const values = rows.map((row) => finiteNumber(row[metric.key])).filter((value) => value != null)
  if (!values.length) return <ChartEmpty message={`Chưa đủ số liệu ${metric.label.toLowerCase()} để hiển thị.`} />
  const money = metric.unit === 'đồng'
  const divisor = money ? 1000000 : 1
  const width = 900, height = 290, left = 72, right = 26, top = 28, bottom = 48
  const upper = Math.max(1, ...values) * 1.1
  const x = (index) => left + index * (width - left - right) / Math.max(1, rows.length - 1)
  const y = (value) => top + (1 - value / upper) * (height - top - bottom)
  const path = (items) => {
    let previous = null
    return items.map(({ row, index }) => {
      const value = finiteNumber(row[metric.key])
      if (value == null) { previous = null; return '' }
      const command = previous && nextMonth(previous) === row.month ? 'L' : 'M'
      previous = row.month
      return `${command}${x(index)},${y(value)}`
    }).join(' ')
  }
  const past = observed.map((row, index) => ({ row, index }))
  const future = [...past.slice(-1), ...projected.map((row, index) => ({ row, index: observed.length + index }))]
  const tickStep = Math.max(1, Math.ceil(rows.length / 6))
  return (
    <>
      <p className="u-faint ts-ops-unit">Đơn vị: {money ? 'triệu đồng' : 'học viên'}</p>
      <svg className="ts-ops-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-labelledby={`${id}-title ${id}-description`}>
        <title id={`${id}-title`}>{`${metric.label}: số ghi nhận và dự phóng`}</title>
        <desc id={`${id}-description`}>Nét liền là số ghi nhận; nét đứt là dự phóng sau kỳ dữ liệu cuối. Bảng bên dưới cung cấp giá trị từng tháng.</desc>
        {[0, 0.5, 1].map((fraction) => <g key={fraction}>
          <line x1={left} x2={width - right} y1={y(upper * fraction)} y2={y(upper * fraction)} stroke="var(--divider)" />
          <text x={left - 12} y={y(upper * fraction) + 4} textAnchor="end">{formatNumber(upper * fraction / divisor, money ? 1 : 0)}</text>
        </g>)}
        <path d={path(past)} fill="none" stroke={metric.color} strokeWidth="3" />
        <path d={path(future)} fill="none" stroke={metric.color} strokeWidth="3" strokeDasharray="7 5" />
        {rows.map((row, index) => <g key={row.month}>
          {finiteNumber(row[metric.key]) != null && <circle cx={x(index)} cy={y(row[metric.key])} r="4" stroke={metric.color} strokeWidth="2" fill={index < observed.length ? metric.color : '#fff'}>
            <title>{`${monthLabel(row.month)} · ${row.status}: ${formatNumber(row[metric.key])} ${metric.unit}`}</title>
          </circle>}
          {(index % tickStep === 0 || index === rows.length - 1) && <text x={x(index)} y={height - 16} textAnchor="middle">{monthLabel(row.month)}</text>}
        </g>)}
      </svg>
      <div className="ts-ops-legend" style={{ '--series-color': metric.color }}>
        <span><i />Ghi nhận</span><span><i className="is-projected" />Dự phóng</span>
      </div>
    </>
  )
}

export function OperationalForecastContent({ data, onRefresh }) {
  const [selected, setSelected] = useState('students')
  const view = buildOperationalForecast(data)
  if (!view.sourceMatches) return <Notice tone="amber" title="Chưa thể hiển thị dự báo">
    <p>Dữ liệu báo cáo đã thay đổi hoặc kết quả dự báo chưa được cập nhật. Vui lòng kiểm tra lại trước khi sử dụng.</p>
    <Btn size="sm" onClick={onRefresh}>Kiểm tra lại</Btn>
  </Notice>
  const selectedMetric = METRICS.find((metric) => metric.key === selected) ?? METRICS[0]
  const rows = [...view.observed, ...view.projected]
  const next = view.projected[0]
  const columns = [
    { key: 'month', label: 'Tháng', width: '10%', render: (row) => <strong>{monthLabel(row.month)}</strong> },
    { key: 'status', label: 'Loại số liệu', width: '13%', render: (row) => <Chip tone={row.status === 'Dự phóng' ? 'sky' : 'green'}>{row.status}</Chip> },
    { key: 'students', label: 'Quy mô học viên', width: '16%', align: 'right', render: (row) => formatNumber(row.students) },
    { key: 'revenue', label: 'Doanh thu (đồng)', width: '18%', align: 'right', render: (row) => formatNumber(row.revenue) },
    { key: 'expense', label: 'Chi phí (đồng)', width: '18%', align: 'right', render: (row) => formatNumber(row.expense) },
    { key: 'profit', label: 'Chênh lệch thu chi (đồng)', width: '25%', align: 'right', render: (row) => formatNumber(row.profit) },
  ]
  const qualityColumns = [
    { key: 'label', label: 'Chỉ số', width: '24%' }, { key: 'method', label: 'Phương pháp', width: '20%', render: (row) => methodLabel(row.method) },
    { key: 'n', label: 'Số kỳ test 1 tháng', width: '14%', align: 'right', render: (row) => formatNumber(row.h1.n, 0) },
    { key: 'mae', label: 'Sai số tuyệt đối TB (MAE)', width: '20%', align: 'right', render: (row) => `${formatNumber(row.h1.mae)} ${row.unit}` },
    { key: 'wape', label: 'Sai số WAPE', width: '10%', align: 'right', render: (row) => finiteNumber(row.h1.wape) == null ? '—' : `${formatNumber(row.h1.wape * 100)}%` },
    { key: 'h3', label: 'Số kỳ test 3 tháng', width: '12%', align: 'right', render: (row) => formatNumber(row.h3.n, 0) },
  ]
  const split = view.quality[0]?.split
  function download() {
    const url = URL.createObjectURL(new Blob([operationalForecastCSV(data, view)], { type: 'text/csv;charset=utf-8' }))
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `NekoEDU-du-bao-van-hanh-${data.as_of}.csv`
    anchor.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  return <>
    <Notice tone="blue" title="Dự báo vận hành">
      <p>Kỳ báo cáo đến <strong>{dateLabel(data.as_of)}</strong> · {view.observed.length} tháng ghi nhận.</p>
      <p>Quy mô học viên đang học khác với số tuyển sinh mới. Các kỳ sau ngày chốt là dự phóng, chưa được xác nhận bằng số thực tế.</p>
    </Notice>
    <div className="ts-ops-toolbar">
      <span className="u-faint">{next ? `Dự phóng ${monthLabel(view.projected[0].month)}–${monthLabel(view.projected.at(-1).month)}` : 'Chưa có dự phóng phù hợp kỳ báo cáo'}</span>
      <div className="u-row"><Btn variant="ghost" size="sm" icon={RefreshCw} onClick={onRefresh}>Tải lại</Btn><Btn variant="soft" size="sm" icon={Download} onClick={download} disabled={!rows.length}>Xuất bảng CSV</Btn></div>
    </div>
    <div className="u-grid u-grid--3 ts-ops-stats">
      {METRICS.map((metric) => <MiniStat key={metric.key} label={`${metric.label} · ${next ? monthLabel(next.month) : 'chưa có dự phóng'}`}
        value={metric.unit === 'đồng' ? formatMoney(next?.[metric.key]) : formatNumber(next?.[metric.key])}
        accent={metric.color} lg />)}
    </div>
    <Card className="ts-ops-chart-card">
      <CardHead title="Số ghi nhận và dự phóng" sub="Nét liền: dữ liệu đã ghi nhận. Nét đứt: dự phóng từ kỳ dữ liệu cuối.">
        <label className="ts-ops-select">Chỉ số<select value={selected} onChange={(event) => setSelected(event.target.value)}>{METRICS.map((metric) => <option key={metric.key} value={metric.key}>{metric.label}</option>)}</select></label>
      </CardHead>
      <OperationalChart observed={view.observed} projected={view.projected} metric={selectedMetric} />
    </Card>
    <Card className="ts-ops-table">
      <CardHead title="Bảng số liệu theo tháng" sub="Quy mô dự phóng là giá trị ước tính, có thể có phần thập phân. Chênh lệch thu chi = doanh thu − chi phí." />
      <DataTable columns={columns} rows={rows} rowKey="month" rowClass={(row) => row.status === 'Dự phóng' ? 'ts-ops-projected' : ''} empty="Chưa đủ số liệu để hiển thị." />
    </Card>
    <Card className="ts-ops-table">
      <CardHead title="Đánh giá trên dữ liệu kiểm thử" sub={split?.test ? `Tập kiểm thử: ${monthLabel(split.test[0])}–${monthLabel(split.test[1])}. Kết quả dưới đây đánh giá dự báo sau 1 tháng.` : 'Chỉ hiển thị kết quả đánh giá có trong bộ mô hình.'} />
      <DataTable columns={qualityColumns} rows={view.quality} rowKey="key" />
      <p className="u-faint ts-ops-note">Số kỳ kiểm thử còn ít. WAPE là sai số, không phải độ tin cậy. Chưa chứng minh mô hình ML tốt hơn phương pháp xu hướng; chưa có khoảng tin cậy được hiệu chỉnh.</p>
      <details className="ts-ops-details"><summary>Phạm vi sử dụng dự báo</summary><ul>
        <li>Dự phóng cho ba tháng sau kỳ dữ liệu cuối; chưa có kết quả dự báo cả năm.</li>
        <li>Chuỗi số liệu còn ngắn, chưa đủ hai năm để đánh giá tính mùa vụ.</li>
        <li>Quy mô học viên đang học không đại diện số tuyển sinh mới.</li>
        <li>Chưa đủ lịch sử hoàn thành khóa và nghỉ học để công bố xác suất tái đăng ký hoặc nghỉ học.</li>
      </ul></details>
    </Card>
  </>
}

export default function OperationalForecast() {
  const [state, setState] = useState({ loading: true, data: null, error: '' })
  const [revision, setRevision] = useState(0)
  const refresh = () => setRevision((value) => value + 1)
  useEffect(() => {
    const controller = new AbortController()
    setState({ loading: true, data: null, error: '' })
    getOperationalForecast(controller.signal).then((data) => {
      if (!controller.signal.aborted) setState({ loading: false, data, error: '' })
    }).catch((error) => {
      if (!controller.signal.aborted) setState({ loading: false, data: null, error: operationError(error) })
    })
    return () => controller.abort()
  }, [revision])
  if (state.loading) return <div role="status"><Notice tone="blue" title="Đang tải dự báo vận hành…" /></div>
  if (state.error) return <div role="alert"><Notice tone="red" title="Chưa tải được dự báo vận hành"><p>{state.error}</p><Btn size="sm" onClick={refresh}>Thử lại</Btn></Notice></div>
  return <OperationalForecastContent data={state.data} onRefresh={refresh} />
}
