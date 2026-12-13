import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { CalendarDays } from 'lucide-react'
import { placeFinancialTooltip } from './financialChartInteraction'
import './financialTrendTooltip.css'

export function FinancialTrendTooltipContent({ id, item, copy, tooltipRef, style, visible = true, moving = false }) {
  const { text, number, percent, month } = copy
  const amount = value => {
    const formatted = number(value)
    return formatted === '—' ? formatted : text('chart.amount', { amount: formatted })
  }
  const rows = [
    { key: 'revenue', color: '#1a6fc9', value: item.revenue_vnd },
    { key: 'expenses', color: '#d97706', value: item.expenses_vnd },
    { key: 'profit', color: '#0d9488', value: item.net_income_vnd },
  ]
  return (
    <div id={id} ref={tooltipRef} role="tooltip" className="financial-trend-tooltip" style={style} data-visible={visible ? 'true' : 'false'} data-moving={moving ? 'true' : 'false'} aria-hidden={!visible}>
      <div className="financial-trend-tooltip__surface">
        <strong className="financial-trend-tooltip__month">
          <span className="financial-trend-tooltip__calendar" aria-hidden="true"><CalendarDays size={15} strokeWidth={1.8} /></span>
          {text('chart.month', { period: month(item.month) })}
        </strong>
        <dl>
          {rows.map(row => (
            <div key={row.key} className="financial-trend-tooltip__row">
              <dt><span className="financial-trend-tooltip__dot" style={{ background: row.color, boxShadow: `0 0 0 3px ${row.color}12` }} aria-hidden="true" />{text(`chart.${row.key}`)}</dt>
              <dd>{amount(row.value)}</dd>
            </div>
          ))}
          <div className="financial-trend-tooltip__row financial-trend-tooltip__row--ratio">
            <dt>{text('chart.ratio')}</dt>
            <dd>{percent(item.expense_ratio_pct)}</dd>
          </div>
        </dl>
      </div>
    </div>
  )
}

export default function FinancialTrendTooltip({ id, anchor, item, copy }) {
  const tooltipRef = useRef(null)
  const [position, setPosition] = useState(null)
  const [retained, setRetained] = useState(null)
  // Reuse the card between months and retain it briefly for a fade-out.
  useEffect(() => {
    if (anchor && item) {
      setRetained({ anchor, item })
      return
    }
    const timer = setTimeout(() => {
      setRetained(null)
      setPosition(null)
    }, 180)
    return () => clearTimeout(timer)
  }, [anchor, item])
  const displayedAnchor = anchor && item ? anchor : retained?.anchor
  const displayedItem = anchor && item ? item : retained?.item
  const target = displayedAnchor?.ownerDocument?.body

  useLayoutEffect(() => {
    const tooltip = tooltipRef.current
    const doc = displayedAnchor?.ownerDocument
    const view = doc?.defaultView
    if (!tooltip || !displayedAnchor || !view) return
    let frame = null
    const update = (animate = false) => {
      const next = placeFinancialTooltip(displayedAnchor.getBoundingClientRect(), tooltip.getBoundingClientRect(), {
        width: doc.documentElement.clientWidth || view.innerWidth,
        height: view.innerHeight,
      })
      setPosition(previous => previous?.left === next.left && previous?.top === next.top && previous?.visible === next.visible ? previous : { ...next, moving: animate && previous != null })
    }
    const scheduleUpdate = () => {
      if (frame != null) view.cancelAnimationFrame(frame)
      // Scroll and resize corrections immediately follow the column.
      frame = view.requestAnimationFrame(() => update())
    }
    update(true)
    view.addEventListener('resize', scheduleUpdate)
    view.addEventListener('scroll', scheduleUpdate, true)
    const observer = view.ResizeObserver ? new view.ResizeObserver(scheduleUpdate) : null
    observer?.observe(tooltip)
    observer?.observe(displayedAnchor.ownerSVGElement || displayedAnchor)
    return () => {
      if (frame != null) view.cancelAnimationFrame(frame)
      view.removeEventListener('resize', scheduleUpdate)
      view.removeEventListener('scroll', scheduleUpdate, true)
      observer?.disconnect()
    }
  }, [displayedAnchor, target, copy, displayedItem])

  if (!target || !displayedItem) return null
  return createPortal(
    <FinancialTrendTooltipContent
      id={id}
      item={displayedItem}
      copy={copy}
      tooltipRef={tooltipRef}
      visible={Boolean(anchor && item && position?.visible)}
      moving={position?.moving}
      style={{ left: position?.left ?? 0, top: position?.top ?? 0, visibility: position?.visible ? 'visible' : 'hidden' }}
    />,
    target,
  )
}
