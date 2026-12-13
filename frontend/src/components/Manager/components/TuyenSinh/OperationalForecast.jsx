import { useEffect, useId, useState } from 'react'
import { ArrowRight, CheckCircle2, Download, RefreshCw, Wallet } from 'lucide-react'
import { Btn, Card, CardHead, Chip, DataTable, MiniStat, Notice } from '../../../../common/ui'
import { ActionInsightBox, TechDetailsButton, formatApproxAccuracy } from '../../../../common/aiCopy'
import { getOperationalForecast } from '../../../../api/ai'
import { operationError } from '../../../../api/finance'
import { ChartEmpty } from './charts'
import { METRICS, buildOperationalForecast, dateLabel, finiteNumber, formatMoney, formatNumber, monthKey, monthLabel, operationalForecastCSV } from './forecastData'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


function nextMonth(month) {
  const [year, number] = month.split('-').map(Number)
  return number === 12 ? `${year + 1}-01` : `${year}-${String(number + 1).padStart(2, '0')}`
}

function formatForecastDifference(row, language, uiT) {
  const difference = finiteNumber(row.h1.mae)
  if (difference == null || difference < 0) return null
  const locale = language === 'en' ? 'en-US' : 'vi-VN'
  if (row.unit === 'đồng') {
    if (difference >= 1_000_000) {
      const amount = new Intl.NumberFormat(locale, { maximumFractionDigits: 1 }).format(difference / 1_000_000)
      return uiT('operationalForecast.review.million', undefined, { amount })
    }
    return uiT('{0} đồng', undefined, { 0: difference.toLocaleString(locale, { maximumFractionDigits: 0 }) })
  }
  const count = Math.round(difference)
  return count === 1
    ? uiT('operationalForecast.review.oneStudent')
    : uiT('{0} học viên', undefined, { 0: count.toLocaleString(locale) })
}

export function OperationalChart({ observed, projected, metric }) {
  const { t: uiT } = useUiLanguage()

  const id = useId()
  const rows = [...observed, ...projected]
  const values = rows.map((row) => finiteNumber(row[metric.key])).filter((value) => value != null)
  if (!values.length) return <ChartEmpty message={uiT("Chưa đủ số liệu {0} để hiển thị.", undefined, { "0": metric.label.toLowerCase() })} />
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
      <p className="u-faint ts-ops-unit">{uiT("Đơn vị:")}{' '}{money ? uiT("triệu đồng") : uiT("học viên")}</p>
      <svg className="ts-ops-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-labelledby={`${id}-title ${id}-description`}>
        <title id={`${id}-title`}>{uiT("{0}: số ghi nhận và dự phóng", undefined, { "0": metric.label })}</title>
        <desc id={`${id}-description`}>{uiT("Nét liền là số ghi nhận; nét đứt là dự phóng sau kỳ dữ liệu cuối. Bảng bên dưới cung cấp giá trị từng tháng.")}</desc>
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
        <span><i />{uiT("Thực tế đã ghi nhận")}</span><span><i className="is-projected" />{uiT("Ước tính kỳ tới")}</span>
      </div>
    </>
  )
}

export function OperationalForecastContent({ data, onRefresh }) {
  const { language, t: uiT } = useUiLanguage()

  const [selected, setSelected] = useState('students')
  const view = buildOperationalForecast(data)
  if (!view.sourceMatches) {
    return (
      <Notice tone="amber" title={uiT("Chưa thể hiển thị dự báo")}>
        <p>{uiT("Dữ liệu báo cáo đã thay đổi hoặc kết quả dự báo chưa được cập nhật. Vui lòng kiểm tra lại trước khi sử dụng.")}</p>
        <Btn size="sm" onClick={onRefresh}>{uiT("Kiểm tra lại")}</Btn>
      </Notice>
    )
  }
  const selectedMetric = METRICS.find((metric) => metric.key === selected) ?? METRICS[0]
  const rows = [...view.observed, ...view.projected]
  const next = view.projected[0]
  const columns = [
    { key: 'month', label: 'Tháng', width: '10%', render: (row) => <strong>{monthLabel(row.month)}</strong> },
    { key: 'status', label: 'Loại số liệu', width: '13%', render: (row) => <Chip tone={row.status === 'Dự phóng' ? 'sky' : 'green'}>{row.status === 'Dự phóng' ? uiT("Ước tính") : uiT("Thực tế")}</Chip> },
    { key: 'students', label: 'Quy mô học viên', width: '16%', align: 'right', render: (row) => formatNumber(row.students, 0) },
    { key: 'revenue', label: 'Doanh thu (đồng)', width: '18%', align: 'right', render: (row) => formatNumber(row.revenue) },
    { key: 'expense', label: 'Chi phí (đồng)', width: '18%', align: 'right', render: (row) => formatNumber(row.expense) },
    { key: 'profit', label: 'Chênh lệch thu chi (đồng)', width: '25%', align: 'right', render: (row) => formatNumber(row.profit) },
  ]
  const qualitySummaryColumns = [
    { key: 'label', label: 'Chỉ số vận hành', width: '34%', render: (row) => <strong>{uiT(row.label)}</strong> },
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
      render: () => <span className="u-faint">{uiT("Tính toán dựa trên chuỗi số liệu thực tế hàng tháng của trung tâm")}</span>,
    },
  ]
  const [testStart, testEnd] = view.quality[0]?.split?.test ?? []
  const reviewAdvice = {
    students: uiT('operationalForecast.review.studentsAdvice'),
    revenue: uiT('operationalForecast.review.revenueAdvice'),
    expense: uiT('operationalForecast.review.expenseAdvice'),
  }
  const forecastReview = {
    label: uiT('operationalForecast.review.button'),
    title: uiT('operationalForecast.review.title'),
    subtitle: monthKey(testStart) && monthKey(testEnd)
      ? uiT('operationalForecast.review.period', undefined, { start: monthLabel(testStart), end: monthLabel(testEnd) })
      : uiT('operationalForecast.review.subtitle'),
    items: view.quality.map((row) => {
      const amount = formatForecastDifference(row, language, uiT)
      return {
        label: row.key === 'students' ? uiT('operationalForecast.review.students') : uiT(row.label),
        value: amount == null
          ? uiT('operationalForecast.review.missing')
          : uiT('operationalForecast.review.difference', undefined, { amount }),
        hint: reviewAdvice[row.key],
      }
    }),
    note: uiT('operationalForecast.review.note'),
  }

  const opsInsight = next
    ? uiT("Tháng {0} ước tính quy mô khoảng {1} học viên đang theo học, doanh thu khoảng {2} và chênh lệch thu chi dự kiến {3} — nên rà soát sĩ số lớp và phân bổ ngân sách vận hành tương ứng.", undefined, {
      "0": monthLabel(next.month),
      "1": formatNumber(next.students, 0),
      "2": formatMoney(next.revenue),
      "3": formatMoney(next.profit),
    })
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
              <strong>{uiT("Dự báo Doanh thu & Dòng tiền chi tiết (cảnh báo 3 mức & biên độ an toàn 80%)")}</strong>
              <small className="u-faint" style={{ display: 'block' }}>{uiT("Phân tích dòng tiền chuyên sâu và cảnh báo công nợ được tập trung tại mục Thu chi.")}</small>
            </div>
          </div>
          <Btn variant="soft" size="md" icon={ArrowRight} to="/thuchi">{uiT("Xem dự báo doanh thu & dòng tiền chi tiết tại mục Thu chi")}</Btn>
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
          <span>{uiT("Dữ liệu cập nhật đến")}{' '}<strong>{dateLabel(data.as_of)}</strong>{' '}{uiT("• Tổng hợp")}{' '}{view.observed.length}{' '}{uiT("tháng vận hành thực tế · Sẵn sàng lập kế hoạch 3 tháng tới")}</span>
        </div>
        <div className="u-row" style={{ gap: 8 }}>
          <TechDetailsButton {...forecastReview} />
          <Btn variant="ghost" size="sm" icon={RefreshCw} onClick={onRefresh}>{uiT("Tải lại")}</Btn>
          <Btn variant="soft" size="sm" icon={Download} onClick={download} disabled={!rows.length}>{uiT("Xuất bảng CSV")}</Btn>
        </div>
      </div>

      <div className="u-grid u-grid--3 ts-ops-stats">
        {METRICS.map((metric) => (
          <MiniStat
            key={metric.key}
            label={`${uiT(metric.label)} · ${next ? monthLabel(next.month) : uiT("kỳ tới")}`}
            value={metric.unit === 'đồng'
              ? formatMoney(next?.[metric.key])
              : (finiteNumber(next?.[metric.key]) == null
                ? '—'
                : uiT("{0} học viên", undefined, { "0": formatNumber(next?.[metric.key], 0) }))}
            accent={metric.color}
            lg
          />
        ))}
      </div>

      <Card className="ts-ops-chart-card">
        <CardHead title={uiT("Biểu đồ thực tế và ước tính 3 tháng tới")} sub={uiT("Nét liền là số thực tế đã ghi nhận; nét đứt là ước tính cho các tháng tiếp theo.")}>
          <label className="ts-ops-select">{uiT("Chỉ số")}<select value={selected} onChange={(event) => setSelected(event.target.value)}>
              {METRICS.map((metric) => <option key={metric.key} value={metric.key}>{uiT(metric.label)}</option>)}
            </select>
          </label>
        </CardHead>
        <OperationalChart observed={view.observed} projected={view.projected} metric={selectedMetric} />
      </Card>

      <Card className="ts-ops-table">
        <CardHead title={uiT("Bảng số liệu vận hành theo tháng")} sub={uiT("Chênh lệch thu chi = Doanh thu − Chi phí vận hành.")} />
        <DataTable columns={columns} rows={rows} rowKey="month" rowClass={(row) => row.status === 'Dự phóng' ? 'ts-ops-projected' : ''} empty={uiT("Chưa đủ số liệu để hiển thị.")} />
        <ActionInsightBox items={opsInsight} />
      </Card>

      <Card className="ts-ops-table">
        <CardHead
          title={uiT("Mức độ tin cậy của dự báo vận hành")}
          sub={uiT("Độ chính xác được tính từ kết quả đối chiếu giữa dự báo và số liệu thực tế các tháng trước")}
        >
          <TechDetailsButton {...forecastReview} />
        </CardHead>
        <DataTable columns={qualitySummaryColumns} rows={view.quality} rowKey="key" chevron={false} />
        <details className="ts-ops-details">
          <summary>{uiT("Lưu ý khi sử dụng số liệu dự báo")}</summary>
          <ul>
            <li>{uiT("Số liệu dự phóng tập trung cho 3 tháng kế tiếp từ kỳ chốt sổ gần nhất.")}</li>
            <li>{uiT("Quy mô học viên đang theo học bao gồm cả học viên cũ lẫn học viên mới ghi danh.")}</li>
            <li>{uiT("Các con số ước tính nên được kết hợp cùng kế hoạch mở lớp và tình hình thu học phí thực tế.")}</li>
          </ul>
        </details>
      </Card>
    </>
  )
}

export default function OperationalForecast() {
  const { t: uiT } = useUiLanguage()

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
  if (state.loading) return <div role="status"><Notice tone="blue" title={uiT("Đang tải dự báo vận hành…")} /></div>
  if (state.error) return <div role="alert"><Notice tone="red" title={uiT("Chưa tải được dự báo vận hành")}><p>{state.error}</p><Btn size="sm" onClick={refresh}>{uiT("Thử lại")}</Btn></Notice></div>
  return <OperationalForecastContent data={state.data} onRefresh={refresh} />
}
