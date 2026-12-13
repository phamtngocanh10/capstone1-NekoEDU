
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";
// Biểu đồ từ dữ liệu API; dữ liệu thiếu cần có lời giải thích thay vì khung rỗng.

export function ChartEmpty({ message = 'Chưa có dữ liệu cho biểu đồ này.' }) {
  const { t: uiT } = useUiLanguage()

  return <div className="ts-chart-empty" role="status"><strong>{uiT("Chưa đủ dữ liệu")}</strong><p>{uiT(message)}</p></div>
}

// Thanh ngang. target: vạch mục tiêu (cùng đơn vị với value)
export function HBars({ items, max = 100, target, unit = '%', emptyMessage }) {
  const { t: uiT } = useUiLanguage()

  if (!items.length) return <ChartEmpty message={emptyMessage} />
  return (
    <div className="ts-hbars">
      {target != null && <i className="ts-target" style={{ left: `calc(124px + (100% - 192px) * ${target / max})` }} />}
      {items.map((item) => (
        <div key={item.label} className="ts-hbar">
          <span>{uiT(item.label)}</span>
          <div className="u-progress u-progress--lg" style={{ '--bar': item.color }}>
            <span style={{ width: `${(item.value / max) * 100}%` }} />
          </div>
          <b>{item.value}{unit && (unit.startsWith(' ') ? ` ${uiT(unit.trim())}` : uiT(unit))}</b>
        </div>
      ))}
    </div>
  )
}

// Cột đứng. height: tổng chiều cao biểu đồ (px)
export function VBars({ items, max, height = 190, emptyMessage }) {
  const { t: uiT } = useUiLanguage()

  if (!items.length) return <ChartEmpty message={emptyMessage} />
  const scale = Math.max(1, max ?? 0, ...items.map((item) => item.value))
  const wide = items.length > 14
  const bars = (
    <div className="ts-vbars" style={wide ? { height, minWidth: items.length * 46 } : { height }}>
      {items.map((item) => (
        <div key={item.label} className="ts-vbar">
          <b>{item.value}</b>
          <i style={{ height: Math.round((item.value / scale) * (height - 56)), background: item.color }} />
          <span>{uiT(item.label)}</span>
        </div>
      ))}
    </div>
  )
  return wide ? <div style={{ overflowX: 'auto', paddingBottom: 6 }}>{bars}</div> : bars
}

// Đường xu hướng. points: [{ label, value }]
export function LineChart({ points, min, max, color = 'var(--danger)', unit = '', emptyMessage }) {
  const { t: uiT } = useUiLanguage()

  if (!points.length) return <ChartEmpty message={emptyMessage} />
  const lower = Math.min(min ?? 0, ...points.map((point) => point.value))
  const upper = Math.max(lower + 1, max ?? 0, ...points.map((point) => point.value))
  const width = 560
  const height = 200
  const padding = { left: 24, right: 24, top: 30, bottom: 30 }
  const chartWidth = width - padding.left - padding.right
  const chartHeight = height - padding.top - padding.bottom
  const getX = (index) => padding.left + (index * chartWidth) / Math.max(1, points.length - 1)
  const getY = (value) => padding.top + (1 - (value - lower) / (upper - lower)) * chartHeight
  const linePoints = points.map((point, index) => `${getX(index)},${getY(point.value)}`).join(' ')

  return (
    <svg className="ts-line" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={uiT("Biểu đồ đường xu hướng")}>
      {[0, 0.5, 1].map((position) => (
        <line
          key={position}
          x1={padding.left}
          x2={width - padding.right}
          y1={padding.top + position * chartHeight}
          y2={padding.top + position * chartHeight}
          stroke="var(--divider)"
        />
      ))}
      <polyline fill="none" stroke={color} strokeWidth="2" points={linePoints} />
      {points.map((point, index) => (
        <g key={point.label}>
          <circle cx={getX(index)} cy={getY(point.value)} r="4" fill="#fff" stroke={color} strokeWidth="2" />
          <text x={getX(index)} y={getY(point.value) - 10} textAnchor="middle" fontSize="11" fontWeight="700" fill="var(--text)">{point.value}{unit}</text>
          <text x={getX(index)} y={height - 8} textAnchor="middle" fontSize="10.5" fill="var(--text-faint)">{uiT(point.label)}</text>
        </g>
      ))}
    </svg>
  )
}

// Biểu đồ vành khuyên. segments: [{ value, color }]
export function Donut({ segments, size = 150, thickness = 20, center, emptyMessage }) {
  const { t: uiT } = useUiLanguage()

  const radius = (size - thickness) / 2
  const circumference = 2 * Math.PI * radius
  const total = segments.reduce((sum, segment) => sum + segment.value, 0)
  if (!total) return <ChartEmpty message={emptyMessage} />
  let offset = 0
  return (
    <div className="ts-donut" style={{ width: size, height: size }}>
      <svg viewBox={`0 0 ${size} ${size}`} role="img" aria-label={uiT("Biểu đồ vành khuyên")}>
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="var(--divider)" strokeWidth={thickness} />
        {segments.map((segment, idx) => {
          const length = total > 0 ? (segment.value / total) * circumference : 0
          const startOffset = offset
          offset += length
          return (
            <circle
              key={`${segment.label || segment.color}-${idx}`}
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              stroke={segment.color}
              strokeWidth={thickness}
              strokeDasharray={`${length} ${circumference - length}`}
              strokeDashoffset={-startOffset}
              transform={`rotate(-90 ${size / 2} ${size / 2})`}
            />
          )
        })}
      </svg>
      <div className="ts-donut__c">{center}</div>
    </div>
  )
}
