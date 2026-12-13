import { useEffect, useId, useMemo, useReducer, useRef, useState } from 'react'
import { Activity, RefreshCw, ShieldAlert, ShieldCheck, TrendingUp } from 'lucide-react'
import { Btn, Card, CardHead, Chip, DataTable, MiniStat, Notice } from '../../../../common/ui'
import { ActionInsightBox, RecheckNoteDialog, TechDetailsButton, cleanBusinessText } from '../../../../common/aiCopy'
import { useLanguage } from '../../../../i18n/LanguageContext'
import { createFinancialCopy, financialTechItems } from './financialPresentation'
import { financialMonthSelection } from './financialChartInteraction'
import FinancialTrendTooltip from './FinancialTrendTooltip'
import { getFinancialAiOverview, reviewFinancialWarning } from '../../../../api/ai'
import { operationError } from '../../../../api/finance'
import { useManager } from '../../layout/ManagerContext'

function tierConfig(level, ratioPct = 0) {
  if (Number(ratioPct) >= 100) {
    return {
      tone: 'red',
      chipKey: 'tier.critical',
      bg: '#fef2f2',
      border: '#f87171',
      text: '#991b1b',
      Icon: ShieldAlert,
    }
  }
  if (level === 'RED' || Number(ratioPct) >= 80) {
    return {
      tone: 'amber',
      chipKey: 'tier.warning',
      bg: '#fffbeb',
      border: '#fbbf24',
      text: '#92400e',
      Icon: ShieldAlert,
    }
  }
  if (level === 'YELLOW') {
    return {
      tone: 'amber',
      chipKey: 'tier.caution',
      bg: '#fffbeb',
      border: '#fde68a',
      text: '#92400e',
      Icon: Activity,
    }
  }
  return {
    tone: 'green',
    chipKey: 'tier.safe',
    bg: '#f0fdf4',
    border: '#bbf7d0',
    text: '#166534',
    Icon: ShieldCheck,
  }
}

export function FinancialTrendChart({ trends = [] }) {
  const chartId = useId()
  const tooltipId = `${chartId}-tooltip`
  const chartRef = useRef(null)
  const [selection, selectMonth] = useReducer(financialMonthSelection, null)
  const { language, t } = useLanguage()
  const copy = useMemo(() => createFinancialCopy(language, t), [language, t])
  const { text, money, millions, percent, month } = copy

  useEffect(() => { selectMonth({ type: 'dismiss' }) }, [trends])
  useEffect(() => {
    const doc = chartRef.current?.ownerDocument
    if (!selection || !doc) return
    const dismissOutside = event => {
      if (!chartRef.current?.contains(event.target)) selectMonth({ type: 'dismiss' })
    }
    const dismissOnEscape = event => {
      if (event.key === 'Escape') selectMonth({ type: 'dismiss' })
    }
    doc.addEventListener('pointerdown', dismissOutside, true)
    doc.addEventListener('keydown', dismissOnEscape)
    return () => {
      doc.removeEventListener('pointerdown', dismissOutside, true)
      doc.removeEventListener('keydown', dismissOnEscape)
    }
  }, [selection])

  if (!Array.isArray(trends) || trends.length === 0) return null
  const selectedItem = selection ? trends[selection.index] : null
  const maxVal = Math.max(
    1,
    ...trends.flatMap((t) => [Number(t.revenue_vnd) || 0, Number(t.expenses_vnd) || 0, Math.max(0, Number(t.net_income_vnd) || 0)])
  ) * 1.12

  const width = 760
  const height = 225
  const left = 56
  const right = 20
  const top = 22
  const bottom = 38
  const plotW = width - left - right
  const plotH = height - top - bottom
  const groupW = plotW / Math.max(1, trends.length)
  const barW = Math.min(22, Math.max(12, groupW * 0.22))
  const yOf = (val) => top + (1 - Math.max(0, Number(val) || 0) / maxVal) * plotH

  return (
    <div className="financial-trend">
      <div className="u-row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 6 }}>
        <div>
          <strong style={{ fontSize: 13.5 }}>{text('chart.title')}</strong>
          <small id={`${chartId}-description`} className="u-faint" style={{ display: 'block', fontSize: 12 }}>{text('chart.unit')}</small>
        </div>
        <div className="u-row" style={{ gap: 12, fontSize: 12 }}>
          <span><i style={{ display: 'inline-block', width: 10, height: 10, borderRadius: 3, background: '#1a6fc9', marginRight: 5 }} />{text('chart.revenue')}</span>
          <span><i style={{ display: 'inline-block', width: 10, height: 10, borderRadius: 3, background: '#d97706', marginRight: 5 }} />{text('chart.expenses')}</span>
          <span><i style={{ display: 'inline-block', width: 10, height: 10, borderRadius: 3, background: '#0d9488', marginRight: 5 }} />{text('chart.profit')}</span>
        </div>
      </div>

      <svg ref={chartRef} viewBox={`0 0 ${width} ${height}`} style={{ width: '100%', height: 'auto', display: 'block' }} role="group" aria-label={text('chart.description')} aria-describedby={`${chartId}-description`}>
        <defs>
          <linearGradient id={`${chartId}-hover`} x1="0" y1="0" x2="0.8" y2="1">
            <stop offset="0%" stopColor="#bceff0" stopOpacity="0.34" />
            <stop offset="60%" stopColor="#a6ddf9" stopOpacity="0.18" />
            <stop offset="100%" stopColor="#cdbafb" stopOpacity="0.1" />
          </linearGradient>
        </defs>
        {[0, 0.5, 1].map((frac) => {
          const val = maxVal * frac
          const yPos = yOf(val)
          return (
            <g key={`grid-${frac}`}>
              <line x1={left} x2={width - right} y1={yPos} y2={yPos} stroke="#e2e8f0" strokeDasharray={frac === 0 ? undefined : '4 4'} />
              <text x={left - 8} y={yPos + 4} textAnchor="end" fontSize="11" fill="#64748b">
                {millions(val, 0)}
              </text>
            </g>
          )
        })}

        {trends.map((item, idx) => {
          const cx = left + idx * groupW + groupW / 2
          const rev = Number(item.revenue_vnd) || 0
          const exp = Number(item.expenses_vnd) || 0
          const net = Math.max(0, Number(item.net_income_vnd) || 0)
          const active = selection?.index === idx
          const tip = text('chart.tooltip', { period: month(item.month), revenue: money(item.revenue_vnd), expenses: money(item.expenses_vnd), profit: money(item.net_income_vnd), ratio: percent(item.expense_ratio_pct) })
          const interact = (type, event) => selectMonth({ type, index: idx, anchor: event.currentTarget })
          return (
            <g
              key={`m-${item.month}-${idx}`}
              className="financial-trend__month"
              data-financial-month={item.month}
              data-active={active ? 'true' : 'false'}
              role="button"
              tabIndex={0}
              aria-label={tip}
              aria-pressed={active && selection.mode === 'pinned'}
              aria-describedby={active ? tooltipId : undefined}
              onMouseEnter={event => interact('hover', event)}
              onMouseLeave={event => interact('leave', event)}
              onFocus={event => interact('focus', event)}
              onBlur={event => interact('blur', event)}
              onClick={event => interact('toggle', event)}
              onKeyDown={event => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault()
                  interact('toggle', event)
                } else if (event.key === 'Escape') selectMonth({ type: 'dismiss' })
              }}
            >
              <rect className="financial-trend__hit-area" x={left + idx * groupW} y={0} width={groupW} height={height} rx={6} pointerEvents="all" />
              <rect className="financial-trend__highlight" x={left + idx * groupW + 5} y={8} width={groupW - 10} height={height - 12} rx={12} fill={`url(#${chartId}-hover)`} aria-hidden="true" />
              <g className="financial-trend__bars" aria-hidden="true">
                <rect x={cx - barW * 1.65} y={yOf(rev)} width={barW} height={Math.max(2, top + plotH - yOf(rev))} rx="3" fill="#1a6fc9" />
                <rect x={cx - barW * 0.5} y={yOf(exp)} width={barW} height={Math.max(2, top + plotH - yOf(exp))} rx="3" fill="#d97706" />
                <rect x={cx + barW * 0.65} y={yOf(net)} width={barW} height={Math.max(2, top + plotH - yOf(net))} rx="3" fill="#0d9488" />
              </g>
              <text className="financial-trend__month-label" x={cx} y={height - 12} textAnchor="middle" fontSize="11.5" fontWeight="600" fill="#334155" aria-hidden="true">
                {month(item.month)}
              </text>
            </g>
          )
        })}
      </svg>
      <FinancialTrendTooltip id={tooltipId} anchor={selection?.anchor} item={selectedItem} copy={copy} />
    </div>
  )
}

export default function FinancialAiPanel({ compact = false }) {
  const { notify } = useManager()
  const { t } = useLanguage()
  const [state, setState] = useState({ loading: true, data: null, error: '' })
  const [rev, setRev] = useState(0)
  const [reviewingId, setReviewingId] = useState(null)
  const [recheckWarning, setRecheckWarning] = useState(null)

  async function submitWarningDecision(warning, decision, note = '') {
    setReviewingId(warning.alert_id)
    try {
      await reviewFinancialWarning({
        alert_id: warning.alert_id,
        decision,
        note,
        title: `[${warning.category}] ${cleanBusinessText(warning.message)}`,
        detail: cleanBusinessText(warning.recommended_action),
        severity: warning.level,
      })
      notify(t(decision === 'recheck' ? 'financial.warnings.sent' : 'financial.warnings.approved'))
      if (decision === 'recheck') setRecheckWarning(null)
      setRev((v) => v + 1)
    } catch (err) {
      notify(operationError(err))
    } finally {
      setReviewingId(null)
    }
  }

  useEffect(() => {
    const controller = new AbortController()
    setState((s) => ({ ...s, loading: true, error: '' }))
    getFinancialAiOverview(3, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setState({ loading: false, data, error: '' })
      })
      .catch((err) => {
        if (!controller.signal.aborted) setState({ loading: false, data: null, error: operationError(err) })
      })
    return () => controller.abort()
  }, [rev])

  if (state.loading) {
    return <Notice tone="blue" title={t('financial.loading')} />
  }
  if (state.error || !state.data) {
    return (
      <Notice tone="amber" title={t('financial.loadError')}>
        <p>{state.error || t('financial.noResponse')}</p>
        <Btn size="sm" onClick={() => setRev((v) => v + 1)}>{t('financial.retry')}</Btn>
      </Notice>
    )
  }

  return <FinancialAiPanelContent
    data={state.data}
    compact={compact}
    reviewingId={reviewingId}
    recheckWarning={recheckWarning}
    onRefresh={() => setRev(value => value + 1)}
    onReview={submitWarningDecision}
    onRecheck={setRecheckWarning}
    onCloseRecheck={() => setRecheckWarning(null)}
  />
}

// Keep the API/controller above separate from display copy and number formats.
export function FinancialAiPanelContent({ data, compact = false, reviewingId = null, recheckWarning = null, onRefresh, onReview, onRecheck, onCloseRecheck }) {
  const { language, t } = useLanguage()
  const copy = useMemo(() => createFinancialCopy(language, t), [language, t])
  const { text, number, money, millions, percent, allowance, business, month } = copy
  const { available, fallbackReason, summary = {}, forecast = {}, warnings = [], trends = [], sqlReconciliation = {} } = data
  const ratioPct = forecast.predicted_expense_ratio_pct ?? summary.expense_to_revenue_ratio_pct ?? 0
  const risk = forecast.risk_assessment || {}
  const tier = tierConfig(risk.level || 'GREEN', ratioPct)
  const TierIcon = tier.Icon
  const tierLabel = text(tier.chipKey, { upper: number(tier.chipKey === 'tier.warning' ? 99.9 : 79.9, 1) })
  const drivers = forecast.cross_module_drivers || {}
  const horizonRows = (Array.isArray(forecast.horizon_forecasts) ? forecast.horizon_forecasts : []).map((r, idx) => ({
    ...r,
    _key: r.forecast_month || r.month || `h-${idx}`,
  }))

  const mainLower = forecast.lower_bound_revenue_vnd ?? horizonRows[0]?.lower_bound_revenue_vnd
  const mainUpper = forecast.upper_bound_revenue_vnd ?? horizonRows[0]?.upper_bound_revenue_vnd
  const mainRangeDelta = mainLower != null && mainUpper != null
    ? text('range80', { lower: millions(mainLower), upper: millions(mainUpper) })
    : undefined

  const horizonColumns = [
    { key: 'month', label: text('table.period'), width: '13%', render: (r) => <strong>{month(r.forecast_month || r.month)}</strong> },
    { key: 'rev', label: text('revenue'), width: '17%', render: (r) => money(Math.round(r.predicted_revenue_vnd || 0)) },
    {
      key: 'range80',
      label: text('table.range'),
      width: '23%',
      render: (r) => (r.lower_bound_revenue_vnd != null && r.upper_bound_revenue_vnd != null ? (
        <span title={`${money(Math.round(r.lower_bound_revenue_vnd))} – ${money(Math.round(r.upper_bound_revenue_vnd))}`} style={{ fontSize: 12.5, color: '#334155' }}>
          {millions(r.lower_bound_revenue_vnd)} – {millions(r.upper_bound_revenue_vnd)}
        </span>
      ) : '—'),
    },
    {
      key: 'riskRev', label: text('table.adjustedRevenue'), width: '18%',
      render: (r) => <strong style={{ color: 'var(--primary-2, #0d7377)' }}>{money(Math.round(r.risk_adjusted_revenue_vnd ?? r.predicted_revenue_vnd ?? 0))}</strong>,
    },
    { key: 'exp', label: text('table.expenses'), width: '14%', render: (r) => money(Math.round(r.predicted_expenses_vnd || 0)) },
    {
      key: 'net', label: text('table.profit'), width: '15%',
      render: (r) => <strong className={(r.predicted_net_income_vnd || 0) >= 0 ? 'u-good' : 'u-bad'}>{money(Math.round(r.predicted_net_income_vnd || 0))}</strong>,
    },
  ]

  const techItems = financialTechItems(forecast, drivers, mainLower, mainUpper, copy)

  const insights = []
  if (forecast.predicted_revenue_vnd) {
    const net = Math.round(forecast.predicted_net_income_vnd || 0)
    const rangeNote = mainLower != null && mainUpper != null ? text('actions.range', { lower: millions(mainLower), upper: millions(mainUpper) }) : ''
    insights.push(
      text('actions.forecast', {
        period: month(forecast.forecast_month),
        revenue: money(Math.round(forecast.predicted_revenue_vnd)),
        range: rangeNote,
        adjusted: money(Math.round(forecast.risk_adjusted_revenue_vnd || forecast.predicted_revenue_vnd)),
        profit: money(net),
        ratio: percent(ratioPct),
        status: tierLabel,
      })
    )
  }
  if ((sqlReconciliation.overdueDebtVnd ?? 0) > 0 || (sqlReconciliation.pendingVerificationVnd ?? 0) > 0) {
    const parts = []
    if ((sqlReconciliation.overdueDebtVnd ?? 0) > 0) parts.push(text('actions.collect', { amount: money(sqlReconciliation.overdueDebtVnd) }))
    if ((sqlReconciliation.pendingVerificationVnd ?? 0) > 0) parts.push(text('actions.reconcile', { amount: money(sqlReconciliation.pendingVerificationVnd) }))
    insights.push(text('actions.cashflow', { actions: parts.join(text('actions.and')) }))
  }

  return (
    <Card>
      <CardHead
        title={text('title')}
        sub={text(available ? 'subtitle' : 'subtitleInternal', { period: month(forecast.forecast_month || summary.period), accuracy: percent(95, 0) })}
      >
        <div className="u-row" style={{ gap: 8, flexWrap: 'wrap' }}>
          <TechDetailsButton
            label={text('tech.button')}
            title={text('tech.title')}
            subtitle={text('tech.subtitle')}
            items={techItems}
            note={text('tech.note')}
          />
          <Chip tone={available ? tier.tone : 'amber'}>{available ? tierLabel : text('internalFigures')}</Chip>
          <Btn size="sm" variant="ghost" icon={RefreshCw} onClick={onRefresh}>{text('refresh')}</Btn>
        </div>
      </CardHead>

      {!available && fallbackReason && (
        <Notice tone="amber" title={text('fallbackTitle')}>
          <p>{business(fallbackReason)}</p>
        </Notice>
      )}

      <div
        style={{
          background: tier.bg,
          border: `1px solid ${tier.border}`,
          color: tier.text,
          borderRadius: 12,
          padding: '12px 16px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 12,
          flexWrap: 'wrap',
          marginBottom: 14,
        }}
      >
        <div className="u-row" style={{ gap: 10 }}>
          <TierIcon size={20} />
          <div>
            <strong>{text('status', { status: tierLabel, ratio: percent(ratioPct) })}</strong>
            <div style={{ fontSize: 12.5 }}>
              {text('advice', { advice: business(risk.action_required) || text('defaultAdvice') })}
            </div>
          </div>
        </div>
        {summary.financial_health_score != null && (
          <Chip tone={tier.tone}>{text('healthScore', { score: number(summary.financial_health_score, 1) })}</Chip>
        )}
      </div>

      <div className="u-grid u-grid--4" style={{ marginBottom: 14 }}>
        <MiniStat
          label={text('revenueForPeriod', { period: month(forecast.forecast_month) })}
          value={money(Math.round(forecast.predicted_revenue_vnd || 0))}
          delta={mainRangeDelta}
          accent="#1a6fc9"
          lg
        />
        <MiniStat
          label={text('adjustedRevenue')}
          value={money(Math.round(forecast.risk_adjusted_revenue_vnd || 0))}
          delta={drivers.total_risk_haircut_pct != null ? text('allowance', { rate: allowance(drivers.total_risk_haircut_pct) }) : undefined}
          accent="var(--success-fill)"
          lg
        />
        <MiniStat
          label={text('operatingExpenses')}
          value={money(Math.round(forecast.predicted_expenses_vnd || 0))}
          accent="var(--warning-fill)"
          lg
        />
        <MiniStat
          label={text('netProfit')}
          value={money(Math.round(forecast.predicted_net_income_vnd || 0))}
          accent="var(--primary)"
          lg
        />
      </div>

      {!compact && trends.length > 0 && <FinancialTrendChart trends={trends} />}

      {Object.keys(drivers).length > 0 && (
        <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 10, padding: '10px 14px', marginBottom: 14, fontSize: 12.5 }}>
          <div className="u-row" style={{ gap: 6, marginBottom: 6 }}>
            <TrendingUp size={15} />
            <strong>{text('drivers.title')}</strong>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(195px, 1fr))', gap: 8 }}>
            <div>{text('drivers.active')} <strong>{text('studentCount', { count: number(drivers.active_students) })}</strong></div>
            <div>{text('drivers.new')} <strong>+{text('studentCount', { count: number(drivers.ai02_predicted_new_students) })}</strong></div>
            <div>{text('drivers.retention')} <strong>{percent(drivers.ai02_retention_rate_pct)}</strong></div>
            <div>{text('drivers.dropout')} <strong>{percent(drivers.ai02_monthly_dropout_attrition_pct)}</strong></div>
            <div>{text('drivers.overdue')} <strong>{percent(drivers.ai01_tuition_overdue_rate_pct)}</strong></div>
            <div>{text('drivers.badDebt')} <strong>{percent(drivers.ai01_bad_debt_provision_pct)}</strong></div>
          </div>
        </div>
      )}

      {!compact && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 10, marginBottom: 14, fontSize: 12.5 }}>
          <div style={{ background: '#f0fdf4', borderRadius: 8, padding: '8px 12px' }}>
            <small className="u-faint">{text('verified')}</small>
            <div><strong className="u-good">{money(sqlReconciliation.verifiedCollectedVnd ?? 0)}</strong></div>
          </div>
          <div style={{ background: '#fffbeb', borderRadius: 8, padding: '8px 12px' }}>
            <small className="u-faint">{text('pending')}</small>
            <div><strong>{money(sqlReconciliation.pendingVerificationVnd ?? 0)}</strong></div>
          </div>
          <div style={{ background: '#fef2f2', borderRadius: 8, padding: '8px 12px' }}>
            <small className="u-faint">{text('overdue')}</small>
            <div><strong className="u-bad">{money(sqlReconciliation.overdueDebtVnd ?? 0)}</strong></div>
          </div>
        </div>
      )}

      {!compact && horizonRows.length > 0 && (
        <div style={{ marginBottom: warnings.length ? 14 : 0 }}>
          <DataTable columns={horizonColumns} rows={horizonRows} rowKey="_key" chevron={false} empty={text('table.empty')} />
        </div>
      )}

      {!compact && warnings.length > 0 && (
        <div style={{ display: 'grid', gap: 6, marginTop: 12 }}>
          <strong style={{ fontSize: 13 }}>{text('warnings.title', { count: number(warnings.length) })}</strong>
          {warnings.map((w) => (
            <div key={w.alert_id} style={{ background: '#fff7ed', border: '1px solid #fed7aa', borderRadius: 8, padding: '10px 12px', fontSize: 12.5, display: 'grid', gap: 6 }}>
              <div className="u-row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 6 }}>
                <strong>[{business(w.category)}] {business(w.message)}</strong>
                <div className="u-row" style={{ gap: 6, flexWrap: 'wrap' }}>
                  <Chip tone={w.level === 'CRITICAL' || w.level === 'HIGH' ? 'red' : 'amber'}>{business(w.impact_metric)}</Chip>
                  {w.reviewState === 'accepted' && <Chip tone="green">{text('warnings.accepted')}</Chip>}
                  {w.reviewState === 'recheck' && <Chip tone="amber">{text('warnings.recheck')}</Chip>}
                </div>
              </div>
              <small className="u-faint">{text('warnings.action', { action: business(w.recommended_action) })}</small>
              {w.reviewNote && <small className="u-faint">{text('warnings.note')} <span translate="no">{w.reviewNote}</span></small>}
              <div className="u-row" style={{ gap: 6, justifyContent: 'flex-end', flexWrap: 'wrap' }}>
                {w.reviewState !== 'accepted' && (
                  <Btn size="sm" variant="soft" disabled={reviewingId === w.alert_id} onClick={() => onReview(w, 'accepted')}>
                    {text('warnings.approve')}
                  </Btn>
                )}
                <Btn size="sm" variant="ghost" disabled={reviewingId === w.alert_id} onClick={() => onRecheck(w)}>
                  {text('warnings.recheck')}
                </Btn>
              </div>
            </div>
          ))}
        </div>
      )}

      <ActionInsightBox title={text('actions.title')} items={insights} tone={risk.level === 'GREEN' ? 'teal' : 'amber'} />

      <RecheckNoteDialog
        open={Boolean(recheckWarning)}
        title={text('recheck.title')}
        subtitle={recheckWarning ? `[${business(recheckWarning.category)}] ${business(recheckWarning.message)}` : ''}
        defaultNote="Đề nghị kế toán đối chiếu lại số liệu thực tế"
        label={text('recheck.label')}
        placeholder={text('recheck.placeholder')}
        confirmLabel={text('recheck.confirm')}
        busy={reviewingId != null && reviewingId === recheckWarning?.alert_id}
        onConfirm={(note) => recheckWarning && onReview(recheckWarning, 'recheck', note)}
        onClose={onCloseRecheck}
      />
    </Card>
  )
}
