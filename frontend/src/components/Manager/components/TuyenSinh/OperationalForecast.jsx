import { useEffect, useId, useState } from 'react'
import { ArrowRight, CheckCircle2, Download, RefreshCw, Wallet } from 'lucide-react'
import { Btn, Card, CardHead, Chip, DataTable, MiniStat, Notice } from '../../../../common/ui'
import { ActionInsightBox, TechDetailsButton, formatApproxAccuracy } from '../../../../common/aiCopy'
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
        <span><i />Thực tế đã ghi nhận</span><span><i className="is-projected" />Ước tính kỳ tới</span>
      </div>
    </>
  )
}

export function OperationalForecastContent({ data, onRefresh }) {
  const [selected, setSelected] = useState('students')
  const view = buildOperationalForecast(data)
  if (!view.sourceMatches) {
    return (
      <Notice tone="amber" title="Chưa thể hiển thị dự báo">
        <p>Dữ liệu báo cáo đã thay đổi hoặc kết quả dự báo chưa được cập nhật. Vui lòng kiểm tra lại trước khi sử dụng.</p>
        <Btn size="sm" onClick={onRefresh}>Kiểm tra lại</Btn>
      </Notice>
    )
  }
  const selectedMetric = METRICS.find((metric) => metric.key === selected) ?? METRICS[0]
  const rows = [...view.observed, ...view.projected]
  const next = view.projected[0]
  const columns = [
    { key: 'month', label: 'Tháng', width: '10%', render: (row) => <strong>{monthLabel(row.month)}</strong> },
    { key: 'status', label: 'Loại số liệu', width: '13%', render: (row) => <Chip tone={row.status === 'Dự phóng' ? 'sky' : 'green'}>{row.status === 'Dự phóng' ? 'Ước tính' : 'Thực tế'}</Chip> },
    { key: 'students', label: 'Quy mô học viên', width: '16%', align: 'right', render: (row) => formatNumber(row.students) },
    { key: 'revenue', label: 'Doanh thu (đồng)', width: '18%', align: 'right', render: (row) => formatNumber(row.revenue) },
    { key: 'expense', label: 'Chi phí (đồng)', width: '18%', align: 'right', render: (row) => formatNumber(row.expense) },
    { key: 'profit', label: 'Chênh lệch thu chi (đồng)', width: '25%', align: 'right', render: (row) => formatNumber(row.profit) },
  ]
  const qualitySummaryColumns = [
    { key: 'label', label: 'Chỉ số vận hành', width: '34%', render: (row) => <strong>{row.label}</strong> },
    {
      key: 'accuracy',
      label: 'Độ chính xác ước tính',
      width: '26%',
      render: (row) => <Chip tone="green">{formatApproxAccuracy(row.h1.wape, true)}</Chip>,
    },
    {
      key: 'note',
      label: 'Cách ước tính',
      width: '40%',
      render: () => <span className="u-faint">Tính toán dựa trên chuỗi số liệu thực tế hàng tháng của trung tâm</span>,
    },
  ]
  const split = view.quality[0]?.split
  const techItems = view.quality.map((row) => ({
    label: row.label,
    value: `Phương pháp: ${methodLabel(row.method)} · WAPE: ${finiteNumber(row.h1.wape) == null ? '—' : `${formatNumber(row.h1.wape * 100)}%`} · MAE: ${formatNumber(row.h1.mae)} ${row.unit} (${formatNumber(row.h1.n, 0)} kỳ test 1T / ${formatNumber(row.h3.n, 0)} kỳ test 3T)`,
  }))

  const opsInsight = next
    ? `Tháng ${monthLabel(next.month)} ước tính quy mô khoảng ${formatNumber(next.students, 0)} học viên đang theo học, doanh thu khoảng ${formatMoney(next.revenue)} và chênh lệch thu chi dự kiến ${formatMoney(next.profit)} — nên rà soát sĩ số lớp và phân bổ ngân sách vận hành tương ứng.`
    : ''

  function download() {
    const url = URL.createObjectURL(new Blob([operationalForecastCSV(data, view)], { type: 'text/csv;charset=utf-8' }))
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `NekoEDU-du-bao-van-hanh-${data.as_of}.csv`
    anchor.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  return (
    <>
      <Card>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 12,
          }}
        >
          <div className="u-row" style={{ gap: 10 }}>
            <span
              style={{
                width: 36,
                height: 36,
                borderRadius: 10,
                background: '#f0fdfa',
                color: '#0f766e',
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                flexShrink: 0,
              }}
            >
              <Wallet size={18} />
            </span>
            <div>
              <strong>Dự báo Doanh thu &amp; Dòng tiền chi tiết (cảnh báo 3 mức &amp; biên độ an toàn 80%)</strong>
              <small className="u-faint" style={{ display: 'block' }}>
                Số liệu dưới đây phản ánh quy mô vận hành ngắn hạn từ 13 tháng sổ ghi nhận; toàn bộ phân tích dòng tiền chuyên sâu được tập trung tại mục Thu chi để tránh trùng lặp.
              </small>
            </div>
          </div>
          <Btn variant="soft" size="md" icon={ArrowRight} to="/thuchi">
            Xem dự báo doanh thu &amp; dòng tiền chi tiết tại mục Thu chi
          </Btn>
        </div>
      </Card>

      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: 10,
          padding: '9px 14px',
          borderRadius: 10,
          fontSize: 13,
          background: '#f0f9ff',
          border: '1px solid #bae6fd',
          color: '#0c4a6e',
        }}
      >
        <div className="u-row" style={{ gap: 8 }}>
          <CheckCircle2 size={15} />
          <span>
            Dữ liệu cập nhật đến <strong>{dateLabel(data.as_of)}</strong> • Tổng hợp {view.observed.length} tháng vận hành thực tế · Sẵn sàng lập kế hoạch 3 tháng tới
          </span>
        </div>
        <div className="u-row" style={{ gap: 8 }}>
          <TechDetailsButton
            title="Chi tiết kỹ thuật — Đánh giá dự báo vận hành"
            subtitle={split?.test ? `Kiểm thử trên giai đoạn ${monthLabel(split.test[0])}–${monthLabel(split.test[1])}` : 'Thông số sai số kiểm thử mô hình'}
            items={techItems}
            note="Quy mô học viên đang học khác với số tuyển sinh mới. Các số liệu sau ngày chốt là dự phóng tham khảo."
          />
          <Btn variant="ghost" size="sm" icon={RefreshCw} onClick={onRefresh}>Tải lại</Btn>
          <Btn variant="soft" size="sm" icon={Download} onClick={download} disabled={!rows.length}>Xuất bảng CSV</Btn>
        </div>
      </div>

      <div className="u-grid u-grid--3 ts-ops-stats">
        {METRICS.map((metric) => (
          <MiniStat
            key={metric.key}
            label={`${metric.label} · ${next ? monthLabel(next.month) : 'kỳ tới'}`}
            value={metric.unit === 'đồng' ? formatMoney(next?.[metric.key]) : formatNumber(next?.[metric.key])}
            accent={metric.color}
            lg
          />
        ))}
      </div>

      <Card className="ts-ops-chart-card">
        <CardHead title="Biểu đồ thực tế và ước tính 3 tháng tới" sub="Nét liền là số thực tế đã ghi nhận; nét đứt là ước tính cho các tháng tiếp theo.">
          <label className="ts-ops-select">
            Chỉ số
            <select value={selected} onChange={(event) => setSelected(event.target.value)}>
              {METRICS.map((metric) => <option key={metric.key} value={metric.key}>{metric.label}</option>)}
            </select>
          </label>
        </CardHead>
        <OperationalChart observed={view.observed} projected={view.projected} metric={selectedMetric} />
      </Card>

      <Card className="ts-ops-table">
        <CardHead title="Bảng số liệu vận hành theo tháng" sub="Chênh lệch thu chi = Doanh thu − Chi phí vận hành." />
        <DataTable columns={columns} rows={rows} rowKey="month" rowClass={(row) => row.status === 'Dự phóng' ? 'ts-ops-projected' : ''} empty="Chưa đủ số liệu để hiển thị." />
        <ActionInsightBox items={opsInsight} />
      </Card>

      <Card className="ts-ops-table">
        <CardHead
          title="Mức độ tin cậy của dự báo vận hành"
          sub="Độ chính xác được tính từ kết quả đối chiếu giữa dự báo và số liệu thực tế các tháng trước"
        >
          <TechDetailsButton
            title="Chi tiết kỹ thuật — Sai số WAPE & MAE"
            items={techItems}
          />
        </CardHead>
        <DataTable columns={qualitySummaryColumns} rows={view.quality} rowKey="key" chevron={false} />
        <details className="ts-ops-details">
          <summary>Lưu ý khi sử dụng số liệu dự báo</summary>
          <ul>
            <li>Số liệu dự phóng tập trung cho 3 tháng kế tiếp từ kỳ chốt sổ gần nhất.</li>
            <li>Quy mô học viên đang theo học bao gồm cả học viên cũ lẫn học viên mới ghi danh.</li>
            <li>Các con số ước tính nên được kết hợp cùng kế hoạch mở lớp và tình hình thu học phí thực tế.</li>
          </ul>
        </details>
      </Card>
    </>
  )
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
