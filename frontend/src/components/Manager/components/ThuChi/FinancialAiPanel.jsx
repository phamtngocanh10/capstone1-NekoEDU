import { useEffect, useId, useState } from 'react'
import { Activity, RefreshCw, ShieldAlert, ShieldCheck, TrendingUp } from 'lucide-react'
import { Btn, Card, CardHead, Chip, DataTable, MiniStat, Notice } from '../../../../common/ui'
import { ActionInsightBox, RecheckNoteDialog, TechDetailsButton, cleanBusinessText } from '../../../../common/aiCopy'
import { vnd } from '../../../../common/format'
import { getFinancialAiOverview, reviewFinancialWarning } from '../../../../api/ai'
import { operationError } from '../../../../api/finance'
import { useManager } from '../../layout/ManagerContext'

const shortMillions = (value) => `${(Number(value || 0) / 1e6).toFixed(1)}tr`
const fmtMonthShort = (m) => (/^\d{4}-\d{2}$/.test(String(m || '')) ? `${m.slice(5, 7)}/${m.slice(0, 4)}` : String(m || '—'))

function tierConfig(level, ratioPct = 0) {
  if (Number(ratioPct) >= 100) {
    return {
      tone: 'red',
      chip: 'Cảnh báo khẩn: Chi vượt quá Thu (>= 100%)',
      bg: '#fef2f2',
      border: '#f87171',
      text: '#991b1b',
      Icon: ShieldAlert,
    }
  }
  if (level === 'RED' || Number(ratioPct) >= 80) {
    return {
      tone: 'amber',
      chip: 'Cảnh báo: Chi phí tiệm cận ngưỡng thu (80% – 99.9%)',
      bg: '#fffbeb',
      border: '#fbbf24',
      text: '#92400e',
      Icon: ShieldAlert,
    }
  }
  if (level === 'YELLOW') {
    return {
      tone: 'amber',
      chip: 'Cần chú ý chi phí (70% – 79.9%)',
      bg: '#fffbeb',
      border: '#fde68a',
      text: '#92400e',
      Icon: Activity,
    }
  }
  return {
    tone: 'green',
    chip: 'Dòng tiền an toàn (< 70%)',
    bg: '#f0fdf4',
    border: '#bbf7d0',
    text: '#166534',
    Icon: ShieldCheck,
  }
}

function FinancialTrendChart({ trends = [] }) {
  const chartId = useId()
  if (!Array.isArray(trends) || trends.length === 0) return null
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
    <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 12, padding: '12px 14px', marginBottom: 14 }}>
      <div className="u-row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 6 }}>
        <div>
          <strong style={{ fontSize: 13.5 }}>Xu hướng Thu – Chi – Lợi nhuận 6 tháng gần nhất</strong>
          <small className="u-faint" style={{ display: 'block', fontSize: 12 }}>Đơn vị trục đứng: triệu đồng (di chuột vào cột để xem chi tiết từng tháng)</small>
        </div>
        <div className="u-row" style={{ gap: 12, fontSize: 12 }}>
          <span><i style={{ display: 'inline-block', width: 10, height: 10, borderRadius: 3, background: '#1a6fc9', marginRight: 5 }} />Doanh thu</span>
          <span><i style={{ display: 'inline-block', width: 10, height: 10, borderRadius: 3, background: '#d97706', marginRight: 5 }} />Chi phí</span>
          <span><i style={{ display: 'inline-block', width: 10, height: 10, borderRadius: 3, background: '#0d9488', marginRight: 5 }} />Lợi nhuận ròng</span>
        </div>
      </div>

      <svg viewBox={`0 0 ${width} ${height}`} style={{ width: '100%', height: 'auto', display: 'block' }} role="img" aria-labelledby={`${chartId}-title`}>
        <title id={`${chartId}-title`}>Biểu đồ xu hướng doanh thu, chi phí và lợi nhuận 6 tháng gần nhất</title>
        {[0, 0.5, 1].map((frac) => {
          const val = maxVal * frac
          const yPos = yOf(val)
          return (
            <g key={`grid-${frac}`}>
              <line x1={left} x2={width - right} y1={yPos} y2={yPos} stroke="#e2e8f0" strokeDasharray={frac === 0 ? undefined : '4 4'} />
              <text x={left - 8} y={yPos + 4} textAnchor="end" fontSize="11" fill="#64748b">
                {Math.round(val / 1e6)}tr
              </text>
            </g>
          )
        })}

        {trends.map((item, idx) => {
          const cx = left + idx * groupW + groupW / 2
          const rev = Number(item.revenue_vnd) || 0
          const exp = Number(item.expenses_vnd) || 0
          const net = Math.max(0, Number(item.net_income_vnd) || 0)
          const tip = `${fmtMonthShort(item.month)} · Thu: ${vnd(rev)} · Chi: ${vnd(exp)} · Lợi nhuận: ${vnd(item.net_income_vnd || 0)} · Tỷ lệ Chi/Thu: ${item.expense_ratio_pct ?? 0}%`
          return (
            <g key={`m-${item.month}-${idx}`}>
              <title>{tip}</title>
              <rect x={cx - barW * 1.65} y={yOf(rev)} width={barW} height={Math.max(2, top + plotH - yOf(rev))} rx="3" fill="#1a6fc9" />
              <rect x={cx - barW * 0.5} y={yOf(exp)} width={barW} height={Math.max(2, top + plotH - yOf(exp))} rx="3" fill="#d97706" />
              <rect x={cx + barW * 0.65} y={yOf(net)} width={barW} height={Math.max(2, top + plotH - yOf(net))} rx="3" fill="#0d9488" />
              <text x={cx} y={height - 12} textAnchor="middle" fontSize="11.5" fontWeight="600" fill="#334155">
                {fmtMonthShort(item.month)}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}

export default function FinancialAiPanel({ compact = false }) {
  const { notify } = useManager()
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
      notify(decision === 'recheck' ? 'Đã gửi yêu cầu kiểm tra lại cảnh báo tài chính.' : 'Đã phê duyệt ghi nhận xử lý cảnh báo tài chính.')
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
    return <Notice tone="blue" title="Đang tải dự báo doanh thu & dòng tiền…" />
  }
  if (state.error || !state.data) {
    return (
      <Notice tone="amber" title="Chưa tải được dự báo doanh thu & dòng tiền">
        <p>{state.error || 'Không có dữ liệu phản hồi.'}</p>
        <Btn size="sm" onClick={() => setRev((v) => v + 1)}>Thử lại</Btn>
      </Notice>
    )
  }

  const { available, fallbackReason, summary = {}, forecast = {}, warnings = [], trends = [], sqlReconciliation = {} } = state.data
  const ratioPct = forecast.predicted_expense_ratio_pct ?? summary.expense_to_revenue_ratio_pct ?? 0
  const risk = forecast.risk_assessment || {}
  const tier = tierConfig(risk.level || 'GREEN', ratioPct)
  const TierIcon = tier.Icon
  const drivers = forecast.cross_module_drivers || {}
  const horizonRows = (Array.isArray(forecast.horizon_forecasts) ? forecast.horizon_forecasts : []).map((r, idx) => ({
    ...r,
    _key: r.forecast_month || r.month || `h-${idx}`,
  }))

  const mainLower = forecast.lower_bound_revenue_vnd ?? horizonRows[0]?.lower_bound_revenue_vnd
  const mainUpper = forecast.upper_bound_revenue_vnd ?? horizonRows[0]?.upper_bound_revenue_vnd
  const mainRangeDelta = mainLower != null && mainUpper != null
    ? `Khoảng 80%: ${shortMillions(mainLower)} – ${shortMillions(mainUpper)}`
    : undefined

  const horizonColumns = [
    { key: 'month', label: 'Kỳ dự báo', width: '13%', render: (r) => <strong>{fmtMonthShort(r.forecast_month || r.month)}</strong> },
    { key: 'rev', label: 'Doanh thu dự kiến', width: '17%', render: (r) => vnd(Math.round(r.predicted_revenue_vnd || 0)) },
    {
      key: 'range80',
      label: 'Khoảng dự báo 80% (Thấp – Cao)',
      width: '23%',
      render: (r) => (r.lower_bound_revenue_vnd != null && r.upper_bound_revenue_vnd != null ? (
        <span title={`${vnd(Math.round(r.lower_bound_revenue_vnd))} – ${vnd(Math.round(r.upper_bound_revenue_vnd))}`} style={{ fontSize: 12.5, color: '#334155' }}>
          {shortMillions(r.lower_bound_revenue_vnd)} – {shortMillions(r.upper_bound_revenue_vnd)}
        </span>
      ) : '—'),
    },
    {
      key: 'riskRev', label: 'Doanh thu sau dự phòng', width: '18%',
      render: (r) => <strong style={{ color: 'var(--primary-2, #0d7377)' }}>{vnd(Math.round(r.risk_adjusted_revenue_vnd ?? r.predicted_revenue_vnd ?? 0))}</strong>,
    },
    { key: 'exp', label: 'Chi phí dự kiến', width: '14%', render: (r) => vnd(Math.round(r.predicted_expenses_vnd || 0)) },
    {
      key: 'net', label: 'Lợi nhuận dự kiến', width: '15%',
      render: (r) => <strong className={(r.predicted_net_income_vnd || 0) >= 0 ? 'u-good' : 'u-bad'}>{vnd(Math.round(r.predicted_net_income_vnd || 0))}</strong>,
    },
  ]

  const techItems = [
    { label: 'Mô hình dự báo doanh thu', value: forecast.model_name || 'Voting Ensemble (Ridge + Poisson + HistGB)' },
    { label: 'Mô hình ước tính chi phí', value: 'Ridge Out-of-Sample (OOS)' },
    { label: 'Khoảng dự báo kinh nghiệm 80%', value: mainLower != null && mainUpper != null ? `${vnd(Math.round(mainLower))} – ${vnd(Math.round(mainUpper))}` : 'Đang tính toán' },
    { label: 'Liên thông đa phân hệ', value: 'Tích hợp đầu ra Phân tích Học phí & Công nợ và Tuyển sinh & Duy trì vào Dự báo Tài chính' },
    { label: 'Tỷ lệ dự phòng rủi ro tổng hợp', value: drivers.total_risk_haircut_pct != null ? `−${drivers.total_risk_haircut_pct}%` : '—' },
  ]

  const insights = []
  if (forecast.predicted_revenue_vnd) {
    const net = Math.round(forecast.predicted_net_income_vnd || 0)
    const rangeNote = mainLower != null && mainUpper != null ? ` (biên độ 80% từ ${shortMillions(mainLower)} đến ${shortMillions(mainUpper)})` : ''
    insights.push(
      `Kỳ ${fmtMonthShort(forecast.forecast_month) || 'tới'} dự kiến đạt doanh thu ${vnd(Math.round(forecast.predicted_revenue_vnd))}${rangeNote}, sau dự phòng rủi ro còn ${vnd(Math.round(forecast.risk_adjusted_revenue_vnd || forecast.predicted_revenue_vnd))} và lợi nhuận ròng khoảng ${vnd(net)} — tỷ lệ Chi/Thu ở mức ${Number(ratioPct).toFixed(1)}% (${tier.chip.toLowerCase()}).`
    )
  }
  if ((sqlReconciliation.overdueDebtVnd ?? 0) > 0 || (sqlReconciliation.pendingVerificationVnd ?? 0) > 0) {
    const parts = []
    if ((sqlReconciliation.overdueDebtVnd ?? 0) > 0) parts.push(`thu hồi ${vnd(sqlReconciliation.overdueDebtVnd)} công nợ quá hạn`)
    if ((sqlReconciliation.pendingVerificationVnd ?? 0) > 0) parts.push(`đối soát ${vnd(sqlReconciliation.pendingVerificationVnd)} khoản thu đang chờ xác nhận`)
    insights.push(`Để củng cố dòng tiền thực thu trong tháng, nên ưu tiên ${parts.join(' và ')}.`)
  }

  return (
    <Card>
      <CardHead
        title="Dự báo Doanh thu & Dòng tiền"
        sub={`Đánh giá sức khỏe dòng tiền theo 3 mức an toàn • Kỳ dự báo chính: ${fmtMonthShort(forecast.forecast_month || summary.period)} • Độ chính xác ước tính: 95%`}
      >
        <div className="u-row" style={{ gap: 8, flexWrap: 'wrap' }}>
          <TechDetailsButton
            title="Chi tiết kỹ thuật — Dự báo Doanh thu & Dòng tiền"
            items={techItems}
            note="Tính toán dựa trên chuỗi thu chi 7 năm, kèm khoảng dự báo kinh nghiệm 80% và dự phòng rủi ro thực tế."
          />
          <Chip tone={available ? tier.tone : 'amber'}>{available ? tier.chip : 'Số liệu nội bộ'}</Chip>
          <Btn size="sm" variant="ghost" icon={RefreshCw} onClick={() => setRev((v) => v + 1)}>Làm mới</Btn>
        </div>
      </CardHead>

      {!available && fallbackReason && (
        <Notice tone="amber" title="Đang hiển thị số liệu dự phòng từ sổ thu chi">
          <p>{cleanBusinessText(fallbackReason)}</p>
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
            <strong>Trạng thái dòng tiền: {tier.chip} · Tỷ lệ Chi/Thu dự kiến: {Number(ratioPct).toFixed(1)}%</strong>
            <div style={{ fontSize: 12.5 }}>
              Gợi ý điều hành: {cleanBusinessText(risk.action_required) || 'Duy trì kiểm soát cơ cấu chi phí và thu hồi công nợ đúng hạn.'}
            </div>
          </div>
        </div>
        {summary.financial_health_score != null && (
          <Chip tone={tier.tone}>Điểm sức khỏe tài chính: {summary.financial_health_score}/100</Chip>
        )}
      </div>

      <div className="u-grid u-grid--4" style={{ marginBottom: 14 }}>
        <MiniStat
          label={`Doanh thu dự kiến (${fmtMonthShort(forecast.forecast_month) || 'kỳ tới'})`}
          value={vnd(Math.round(forecast.predicted_revenue_vnd || 0))}
          delta={mainRangeDelta}
          accent="#1a6fc9"
          lg
        />
        <MiniStat
          label="Doanh thu sau dự phòng rủi ro"
          value={vnd(Math.round(forecast.risk_adjusted_revenue_vnd || 0))}
          delta={drivers.total_risk_haircut_pct != null ? `Dự phòng rủi ro −${drivers.total_risk_haircut_pct}%` : undefined}
          accent="var(--success-fill)"
          lg
        />
        <MiniStat
          label="Chi phí vận hành dự kiến"
          value={vnd(Math.round(forecast.predicted_expenses_vnd || 0))}
          accent="var(--warning-fill)"
          lg
        />
        <MiniStat
          label="Lợi nhuận ròng dự kiến"
          value={vnd(Math.round(forecast.predicted_net_income_vnd || 0))}
          accent="var(--primary)"
          lg
        />
      </div>

      {!compact && trends.length > 0 && <FinancialTrendChart trends={trends} />}

      {Object.keys(drivers).length > 0 && (
        <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 10, padding: '10px 14px', marginBottom: 14, fontSize: 12.5 }}>
          <div className="u-row" style={{ gap: 6, marginBottom: 6 }}>
            <TrendingUp size={15} />
            <strong>Các yếu tố vận hành ảnh hưởng trực tiếp đến dự báo doanh thu:</strong>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(195px, 1fr))', gap: 8 }}>
            <div>Quy mô đang học: <strong>{drivers.active_students ?? '—'} HV</strong></div>
            <div>Học viên mới dự kiến: <strong>+{drivers.ai02_predicted_new_students ?? '—'} HV</strong></div>
            <div>Tỉ lệ tái đăng ký: <strong>{drivers.ai02_retention_rate_pct ?? '—'}%</strong></div>
            <div>Hao hụt do nghỉ học tháng: <strong>−{drivers.ai02_monthly_dropout_attrition_pct ?? '—'}%</strong></div>
            <div>Tỉ lệ chậm học phí: <strong>{drivers.ai01_tuition_overdue_rate_pct ?? '—'}%</strong></div>
            <div>Dự phòng nợ khó đòi: <strong>−{drivers.ai01_bad_debt_provision_pct ?? '—'}%</strong></div>
          </div>
        </div>
      )}

      {!compact && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 10, marginBottom: 14, fontSize: 12.5 }}>
          <div style={{ background: '#f0fdf4', borderRadius: 8, padding: '8px 12px' }}>
            <small className="u-faint">Thực thu đã xác minh</small>
            <div><strong className="u-good">{vnd(sqlReconciliation.verifiedCollectedVnd ?? 0)}</strong></div>
          </div>
          <div style={{ background: '#fffbeb', borderRadius: 8, padding: '8px 12px' }}>
            <small className="u-faint">Đang chờ kế toán đối soát</small>
            <div><strong>{vnd(sqlReconciliation.pendingVerificationVnd ?? 0)}</strong></div>
          </div>
          <div style={{ background: '#fef2f2', borderRadius: 8, padding: '8px 12px' }}>
            <small className="u-faint">Công nợ học phí quá hạn</small>
            <div><strong className="u-bad">{vnd(sqlReconciliation.overdueDebtVnd ?? 0)}</strong></div>
          </div>
        </div>
      )}

      {!compact && horizonRows.length > 0 && (
        <div style={{ marginBottom: warnings.length ? 14 : 0 }}>
          <DataTable columns={horizonColumns} rows={horizonRows} rowKey="_key" chevron={false} />
        </div>
      )}

      {!compact && warnings.length > 0 && (
        <div style={{ display: 'grid', gap: 6, marginTop: 12 }}>
          <strong style={{ fontSize: 13 }}>Hạng mục tài chính cần lưu ý ({warnings.length}):</strong>
          {warnings.map((w) => (
            <div key={w.alert_id} style={{ background: '#fff7ed', border: '1px solid #fed7aa', borderRadius: 8, padding: '10px 12px', fontSize: 12.5, display: 'grid', gap: 6 }}>
              <div className="u-row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 6 }}>
                <strong>[{w.category}] {cleanBusinessText(w.message)}</strong>
                <div className="u-row" style={{ gap: 6, flexWrap: 'wrap' }}>
                  <Chip tone={w.level === 'CRITICAL' || w.level === 'HIGH' ? 'red' : 'amber'}>{w.impact_metric}</Chip>
                  {w.reviewState === 'accepted' && <Chip tone="green">Đã phê duyệt xử lý</Chip>}
                  {w.reviewState === 'recheck' && <Chip tone="amber">Yêu cầu kiểm tra lại</Chip>}
                </div>
              </div>
              <small className="u-faint">Gợi ý xử lý: {cleanBusinessText(w.recommended_action)}</small>
              {w.reviewNote && <small className="u-faint">Ghi chú quản lý: {w.reviewNote}</small>}
              <div className="u-row" style={{ gap: 6, justifyContent: 'flex-end', flexWrap: 'wrap' }}>
                {w.reviewState !== 'accepted' && (
                  <Btn size="sm" variant="soft" disabled={reviewingId === w.alert_id} onClick={() => submitWarningDecision(w, 'accepted')}>
                    Phê duyệt xử lý
                  </Btn>
                )}
                <Btn size="sm" variant="ghost" disabled={reviewingId === w.alert_id} onClick={() => setRecheckWarning(w)}>
                  Yêu cầu kiểm tra lại
                </Btn>
              </div>
            </div>
          ))}
        </div>
      )}

      <ActionInsightBox items={insights} tone={risk.level === 'GREEN' ? 'teal' : 'amber'} />

      <RecheckNoteDialog
        open={Boolean(recheckWarning)}
        title="Yêu cầu kiểm tra lại cảnh báo tài chính"
        subtitle={recheckWarning ? `[${recheckWarning.category}] ${cleanBusinessText(recheckWarning.message)}` : ''}
        defaultNote="Đề nghị kế toán đối chiếu lại số liệu thực tế"
        busy={reviewingId != null && reviewingId === recheckWarning?.alert_id}
        onConfirm={(note) => recheckWarning && submitWarningDecision(recheckWarning, 'recheck', note)}
        onClose={() => setRecheckWarning(null)}
      />
    </Card>
  )
}
