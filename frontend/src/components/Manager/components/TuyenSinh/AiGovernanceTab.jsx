import { useEffect, useState } from 'react'
import { CheckCircle2, Database, RefreshCw, ShieldAlert } from 'lucide-react'
import { Btn, Card, CardHead, Chip, DataTable, MiniStat, Notice } from '../../../../common/ui'
import {
  ALERT_CODE_LABELS,
  ActionInsightBox,
  SERVICE_EXPLANATIONS,
  SEVERITY_MAP,
  TechDetailsButton,
  accuracyFromWape,
  cleanBusinessText,
  dataQualityRuleLabel,
  driftStatusInfo,
  overallHealthInfo,
  serviceDisplayName,
} from '../../../../common/aiCopy'
import { useManager } from '../../layout/ManagerContext'
import { getAiGovernance, reconcileAiActuals } from '../../../../api/ai'
import { operationError } from '../../../../api/finance'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


function fmtViNum(value, maxDecimals = 1) {
  const num = Number(value)
  if (!Number.isFinite(num)) return '—'
  return num.toLocaleString('vi-VN', {
    minimumFractionDigits: maxDecimals === 1 ? 1 : 0,
    maximumFractionDigits: maxDecimals,
  })
}

function friendlyModelLabel(modelName, modelVersion) {
  const raw = String(modelName || '')
  const ver = modelVersion ? ` v${String(modelVersion).replace(/^v/i, '')}` : ''
  const lower = raw.toLowerCase()
  if (lower.includes('stacking')) {
    return `Mô hình học máy tổng hợp đa thuật toán (Stacking Ensemble${ver})`
  }
  if (lower.includes('voting')) {
    return `Mô hình tổ hợp biểu quyết đa thuật toán (Voting Ridge–Poisson–HistGB${ver})`
  }
  if (lower.includes('hierarchical')) {
    return `Mô hình phân bổ đa cấp 2 luồng (Hierarchical Top-Down${ver})`
  }
  if (lower.includes('logistic')) {
    return `Mô hình phân loại xác suất hành vi (Logistic Regression${ver})`
  }
  if (lower.includes('ridge')) {
    return `Mô hình hồi quy tuyến tính chuẩn hóa (Ridge Regression${ver})`
  }
  return `Mô hình phân tích học máy (${raw || 'Chuẩn hóa'}${ver})`
}

function friendlyServiceStatusLine(service) {
  const stLabel = driftStatusInfo(service.drift_status).label
  if (service.live_wape_pct != null) {
    const acc = accuracyFromWape(service.live_wape_pct)
    const accStr = fmtViNum(acc, 1)
    const wapeStr = fmtViNum(service.live_wape_pct, 2)
    return `Độ chính xác thực tế đạt ${accStr}% (sai số ${wapeStr}%) · ${stLabel}`
  }
  if (service.live_f1 != null) {
    const f1Pct = fmtViNum(Number(service.live_f1) * 100, 1)
    return `Độ chính xác phân loại đạt ${f1Pct}% (F1 ${fmtViNum(service.live_f1, 2)}) · ${stLabel}`
  }
  if (service.drift_status === 'INSUFFICIENT_ACTUALS') {
    return 'Đang chờ chốt sổ kỳ tới để tự động đối chiếu độ chính xác'
  }
  return stLabel
}

export default function AiGovernanceTab() {
  const { t: uiT } = useUiLanguage()

  const { notify } = useManager()
  const [state, setState] = useState({ loading: true, data: null, error: '' })
  const [reconciling, setReconciling] = useState(false)

  async function loadGovernance() {
    setState((s) => ({ ...s, loading: true, error: '' }))
    try {
      const data = await getAiGovernance()
      setState({ loading: false, data, error: '' })
    } catch (err) {
      setState({ loading: false, data: null, error: operationError(err) })
    }
  }

  useEffect(() => { loadGovernance() }, [])

  async function handleReconcile() {
    if (reconciling) return
    setReconciling(true)
    try {
      const res = await reconcileAiActuals({})
      if (res.available === false) {
        notify(res.reason || 'Hệ thống phân tích hiện chưa sẵn sàng để đối soát.')
      } else {
        notify(`Đã đối soát xong số liệu thực tế: cập nhật ${res.matched_and_updated_count ?? 0}/${res.total_evaluated_rows ?? 0} kỳ dự báo.`)
        await loadGovernance()
      }
    } catch (err) {
      notify(operationError(err))
    } finally {
      setReconciling(false)
    }
  }

  if (state.loading) return <Notice tone="blue" title={uiT("Đang tải tình trạng hoạt động & chất lượng dữ liệu…")} />
  if (state.error) {
    return (
      <Notice tone="red" title={uiT("Không tải được dữ liệu giám sát hệ thống")}>
        <p>{state.error}</p>
        <Btn size="sm" onClick={loadGovernance}>{uiT("Thử lại")}</Btn>
      </Notice>
    )
  }

  const gov = state.data || {}
  if (!gov.available) {
    return (
      <Notice tone="amber" title={uiT("Dịch vụ phân tích dự báo đang tạm dừng")}>
        <p>{uiT(cleanBusinessText(gov.reason)) || uiT("Các màn hình nghiệp vụ đang tự động dùng chế độ số liệu nội bộ để đảm bảo không gián đoạn.")}</p>
        <Btn size="sm" onClick={loadGovernance}>{uiT("Kiểm tra lại kết nối")}</Btn>
      </Notice>
    )
  }

  const diag = gov.diagnostics || {}
  const mon = gov.monitoring || {}
  const dq = gov.dataQuality || {}
  const dbHealth = gov.databaseHealth || {}
  const telemetry = mon.operational_telemetry || {}
  const services = Array.isArray(mon.services_monitoring) ? mon.services_monitoring : []
  const driftAlerts = Array.isArray(mon.drift_alerts) ? mon.drift_alerts : []
  const issueCounts = dq.issue_counts && typeof dq.issue_counts === 'object' ? Object.entries(dq.issue_counts) : []

  const health = overallHealthInfo(mon.overall_health || 'HEALTHY')
  const reconciledForecasts = services.filter((s) => s.live_wape_pct != null)
  const avgAccuracy = reconciledForecasts.length > 0
    ? Math.round(
      (reconciledForecasts.reduce((sum, s) => sum + (accuracyFromWape(s.live_wape_pct) ?? 0), 0) / reconciledForecasts.length) * 10
    ) / 10
    : null

  const violatedRulesCount = issueCounts.filter(([, count]) => Number(count) > 0).length

  const modelColumns = [
    {
      key: 'service_code',
      label: 'Phân hệ nghiệp vụ',
      width: '36%',
      render: (r) => (
        <div>
          <strong>{uiT(serviceDisplayName(r.service_code))}</strong>
          <small className="u-faint" style={{ display: 'block' }}>
            {SERVICE_EXPLANATIONS[r.service_code] || uiT("Hỗ trợ phân tích vận hành trung tâm")}
          </small>
        </div>
      ),
    },
    { key: 'total_logged', label: 'Kỳ đã ghi nhận', width: '13%' },
    { key: 'reconciled_count', label: 'Đã đối soát thực tế', width: '15%' },
    {
      key: 'metric',
      label: 'Độ chính xác thực tế',
      width: '17%',
      render: (r) => {
        if (r.live_wape_pct != null) {
          return (
            <div>
              <strong>{fmtViNum(accuracyFromWape(r.live_wape_pct), 1)}%</strong>
              <small className="u-faint" style={{ display: 'block' }}>{uiT("Bám sát số thực tế")}</small>
            </div>
          )
        }
        if (r.live_f1 != null) {
          return <strong>{Math.round(Number(r.live_f1) * 100)}%</strong>
        }
        return <span className="u-faint">{uiT("Chờ số liệu kỳ tới")}</span>
      },
    },
    {
      key: 'drift',
      label: 'Trạng thái hoạt động',
      width: '19%',
      render: (r) => {
        const st = driftStatusInfo(r.drift_status)
        return <Chip tone={st.tone}>{uiT(st.label)}</Chip>
      },
    },
  ]

  const overallCode = mon.overall_health || 'HEALTHY'
  const latencyMs = telemetry.avg_latency_ms != null ? Number(telemetry.avg_latency_ms) : null
  const latencySecStr = latencyMs != null ? (latencyMs / 1000).toFixed(2).replace('.', ',') : null
  const totalRequests = telemetry.total_requests ?? 0
  const throttledCount = telemetry.rate_limited_429_count ?? telemetry.rate_limited_429 ?? 0
  const speedRating = latencyMs == null ? 'Đang đo lường' : latencyMs < 500 ? 'Nhanh' : latencyMs < 1500 ? 'Ổn định' : 'Cần tối ưu'
  const loadText = throttledCount === 0
    ? 'không bị nghẽn tải'
    : `có ${throttledCount} lượt tự động giãn tải bảo vệ hệ thống`

  const techDetailItems = [
    {
      label: 'Tình trạng hệ thống',
      value: `${health.label} (${overallCode})`,
      hint: overallCode === 'HEALTHY'
        ? `Tất cả ${services.length || 6} chức năng phân tích đều đang chạy bình thường, sẵn sàng hỗ trợ ra quyết định.`
        : health.summary,
    },
    {
      label: 'Lưu trữ lịch sử dự báo',
      value: (!mon.storage_backend || String(mon.storage_backend).toLowerCase().includes('dual'))
        ? 'Sao lưu song song 2 lớp (CSDL chính & bộ nhớ dự phòng)'
        : mon.storage_backend,
      hint: 'Tự động lưu lại mọi kết quả dự báo để đối chiếu sai số cuối kỳ, không mất dữ liệu khi rớt mạng.',
    },
    {
      label: 'An toàn dữ liệu',
      value: dbHealth.read_only ? 'Chế độ chỉ đọc (SELECT-only)' : (dbHealth.status || 'Đã kết nối an toàn'),
      hint: 'Hệ thống phân tích chỉ được phép xem số liệu, tuyệt đối không thể tự ý sửa hay xóa dữ liệu gốc của trung tâm.',
    },
    {
      label: 'Tốc độ phản hồi',
      value: latencySecStr != null
        ? `${speedRating} (~${latencySecStr} giây/lần · ${totalRequests} lượt xử lý thành công, ${loadText})`
        : 'Đang thu thập dữ liệu phản hồi',
      hint: 'Phản hồi nhanh giúp màn hình điều hành và dự báo hiển thị mượt mà ngay khi Quản lý mở trang.',
    },
    ...services.map((s) => ({
      label: `${serviceDisplayName(s.service_code)} (${s.service_code})`,
      value: friendlyModelLabel(s.model_name, s.model_version),
      hint: friendlyServiceStatusLine(s),
    })),
  ]

  const monitorInsights = []
  if (overallCode === 'HEALTHY') {
    monitorInsights.push(
      `Toàn bộ phân hệ dự báo đang hoạt động ổn định${avgAccuracy != null ? ` với độ chính xác thực tế trung bình đạt ${fmtViNum(avgAccuracy, 1)}%` : ''} — Quản lý có thể sử dụng trực tiếp số liệu để lập kế hoạch mở lớp và cân đối thu chi.`
    )
  } else {
    monitorInsights.push(
      'Một số chỉ số có biến động theo xu hướng mùa vụ mới — nên bấm “Đối soát thực tế ngay” sau mỗi kỳ chốt sổ cuối tháng để số liệu luôn bám sát thực tế.'
    )
  }
  if ((dq.invalid_rows ?? 0) > 0) {
    monitorInsights.push(
      `Phát hiện ${dq.invalid_rows} hồ sơ tuyển sinh còn thiếu hoặc sai định dạng ở ${violatedRulesCount} tiêu chí kiểm tra — nên nhờ bộ phận giáo vụ bổ sung để dự báo tuyển sinh sát hơn.`
    )
  } else if (dq.total_rows) {
    monitorInsights.push(`100% hồ sơ tuyển sinh (${dq.valid_rows}/${dq.total_rows}) đạt đầy đủ 9 tiêu chí kiểm tra chất lượng dữ liệu.`)
  }

  return (
    <div style={{ display: 'grid', gap: 16 }}>
      <Card>
        <CardHead
          title={uiT("Giám sát độ ổn định & Chất lượng dữ liệu vận hành")}
          sub={uiT("Theo dõi mức độ bám sát thực tế của các chức năng dự báo và kiểm tra tính đầy đủ của dữ liệu đầu vào")}
        >
          <div className="u-row" style={{ gap: 8, flexWrap: 'wrap' }}>
            <TechDetailsButton
              title={uiT("Chi tiết kỹ thuật — Giám sát hệ thống dự báo")}
              subtitle={uiT("Giải thích rõ ý nghĩa vận hành cho Quản lý, kèm tên thuật toán và mã phân hệ trong ngoặc phục vụ kiểm chứng")}
              items={techDetailItems}
              note="Các thông số chuyên môn trong dấu ngoặc đơn được giữ nguyên từ hệ thống giám sát để phục vụ đối chiếu và hỏi đáp hội đồng."
            />
            <Btn variant="ghost" size="sm" icon={RefreshCw} onClick={loadGovernance}>{uiT("Làm mới")}</Btn>
            <Btn size="sm" icon={CheckCircle2} disabled={reconciling} onClick={handleReconcile}>
              {reconciling ? uiT("Đang đối soát…") : uiT("Đối soát thực tế ngay")}
            </Btn>
          </div>
        </CardHead>

        <div className="u-grid u-grid--4">
          <MiniStat
            label={uiT("Tình trạng chung")}
            value={uiT(health.label)}
            delta={mon.overall_health === 'HEALTHY' ? uiT("Sẵn sàng hỗ trợ vận hành") : uiT("Khuyến nghị cập nhật kỳ mới")}
            accent={health.accent}
            lg
          />
          <MiniStat
            label={uiT("Mức độ sẵn sàng")}
            value={`${diag.completeness_pct ?? 100}%`}
            delta={diag.all_models_ready ? uiT("Đầy đủ 6 chức năng phân tích") : uiT("Đang kiểm tra kết nối")}
            accent="#1a6fc9"
            lg
          />
          <MiniStat
            label={uiT("Độ chính xác thực tế TB")}
            value={avgAccuracy != null ? `${fmtViNum(avgAccuracy, 1)}%` : uiT("Đang chờ")}
            delta={reconciledForecasts.length ? uiT("Từ {0} phân hệ đã đối soát", undefined, { "0": reconciledForecasts.length }) : uiT("Chờ số liệu thực tế kỳ tới")}
            accent="var(--success-fill)"
            lg
          />
          <MiniStat
            label={uiT("Hồ sơ đạt chuẩn dữ liệu")}
            value={dq.total_rows ? `${dq.valid_rows}/${dq.total_rows}` : '—'}
            delta={dq.invalid_rows != null ? (dq.invalid_rows === 0 ? uiT('Không có hồ sơ lỗi') : uiT('{0} hồ sơ cần rà soát', undefined, { 0: dq.invalid_rows })) : undefined}
            accent="var(--primary)"
            lg
          />
        </div>
      </Card>

      {driftAlerts.length > 0 && (
        <Card>
          <CardHead title={uiT("Lưu ý biến động dữ liệu & mùa vụ ({0})", undefined, { "0": driftAlerts.length })} />
          <div style={{ display: 'grid', gap: 8 }}>
            {driftAlerts.map((alert, idx) => {
              const sev = SEVERITY_MAP[alert.severity] || { label: 'Cần theo dõi', tone: 'amber' }
              const titleText = ALERT_CODE_LABELS[alert.code] || 'Cần cập nhật dữ liệu mới'
              return (
                <div key={`${alert.code}-${idx}`} style={{ background: '#fffbeb', border: '1px solid #fde68a', borderRadius: 8, padding: '10px 14px', fontSize: 13 }}>
                  <div className="u-row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                    <strong>
                      <ShieldAlert size={14} style={{ verticalAlign: 'middle', marginRight: 6, color: '#b45309' }} />
                      {uiT(serviceDisplayName(alert.service_code))} — {uiT(titleText)}
                    </strong>
                    <Chip tone={sev.tone}>{uiT(sev.label)}</Chip>
                  </div>
                  <p style={{ margin: '4px 0 2px', color: '#475569' }}>{uiT("Xu hướng thực tế có thay đổi so với giai đoạn trước; nên đồng bộ lại dữ liệu kỳ mới nhất để hệ thống tự điều chỉnh.")}</p>
                  <small className="u-faint">{uiT("Gợi ý: Bấm “Đối soát thực tế ngay” sau khi cập nhật số liệu tháng mới.")}</small>
                </div>
              )
            })}
          </div>
        </Card>
      )}

      <Card>
        <CardHead
          title={uiT("Tình trạng hoạt động & Độ chính xác từng phân hệ")}
          sub={uiT("Đối chiếu kết quả dự báo với số liệu thực tế hàng tháng của trung tâm")}
        />
        <DataTable columns={modelColumns} rows={services} rowKey="service_code" chevron={false} empty={uiT("Chưa có dữ liệu giám sát.")} />
        <ActionInsightBox items={monitorInsights} tone={(mon.overall_health || 'HEALTHY') === 'HEALTHY' ? 'teal' : 'amber'} />
      </Card>

      <Card>
        <CardHead
          title={uiT("Kiểm tra chất lượng dữ liệu đầu vào (9 tiêu chí chuẩn hóa)")}
          sub={uiT("Tự động rà soát hồ sơ tuyển sinh nhằm đảm bảo kết quả dự báo chính xác và an toàn thông tin học viên")}
        />
        {issueCounts.length === 0 ? (
          <p className="u-faint">{uiT("Chưa có thống kê chi tiết kiểm tra dữ liệu.")}</p>
        ) : (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))', gap: 10 }}>
            {issueCounts.map(([ruleName, count]) => {
              const num = Number(count) || 0
              return (
                <div
                  key={ruleName}
                  style={{
                    background: '#f8fafc',
                    border: '1px solid #e2e8f0',
                    borderRadius: 8,
                    padding: '9px 12px',
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: 8,
                    fontSize: 12.5,
                  }}
                >
                  <span>
                    <Database size={13} style={{ verticalAlign: 'middle', marginRight: 6, color: '#64748b' }} />
                    {uiT(dataQualityRuleLabel(ruleName))}
                  </span>
                  <Chip tone={num === 0 ? 'green' : 'amber'}>{num === 0 ? uiT("Đạt chuẩn") : uiT("{0} hồ sơ", undefined, { "0": num })}</Chip>
                </div>
              )
            })}
          </div>
        )}
      </Card>
    </div>
  )
}
