import { MessageSquare, RefreshCw, ShieldCheck, TriangleAlert } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { Btn, Card, CardHead, Chip, Notice, Progress } from '../../../../common/ui'
import { ActionInsightBox, TechDetailsButton, cleanBusinessText, riskLevelInfo } from '../../../../common/aiCopy'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


function retentionMeta(prob, priorityLevel) {
  if (priorityLevel === 'HIGH' || prob < 55) {
    return { label: 'Cần ưu tiên tư vấn ngay', tone: 'red', color: 'var(--danger)' }
  }
  if (priorityLevel === 'MEDIUM' || prob < 75) {
    return { label: 'Nên trao đổi sớm', tone: 'amber', color: 'var(--warning-fill)' }
  }
  return { label: 'Gắn bó ổn định', tone: 'green', color: 'var(--success-fill)' }
}

function dropoutToneColor(level, prob) {
  if (level === 'HIGH' || prob >= 50) return 'var(--danger)'
  if (level === 'MEDIUM' || prob >= 25) return 'var(--warning-fill)'
  return 'var(--success-fill)'
}

export default function StudentAiEvaluationCard({ evaluation, loading, error, onRefresh }) {
  const { t: uiT } = useUiLanguage()

  const navigate = useNavigate()

  if (loading && !evaluation) {
    return <Notice tone="blue" title={uiT("Đang phân tích mức độ gắn bó & nguy cơ nghỉ học của học viên…")} />
  }
  if (error && !evaluation) {
    return (
      <Notice tone="amber" title={uiT("Chưa tải được đánh giá học viên")}>
        <p>{uiT(error)}</p>
        <Btn size="sm" onClick={onRefresh}>{uiT("Thử lại")}</Btn>
      </Notice>
    )
  }
  if (!evaluation || !evaluation.found) return null

  const { available, isColdStart, fallbackReason, liveSignals = {}, retention = {}, dropout = {} } = evaluation
  const retProb = Number(retention.probabilityPct ?? 0)
  const dropProb = Number(dropout.probabilityPct ?? 0)
  const retInfo = retentionMeta(retProb, retention.priorityLevel)
  const dropInfo = riskLevelInfo(dropout.riskLevel)
  const dropColor = dropoutToneColor(dropout.riskLevel, dropProb)

  const hasAttendance = liveSignals.attendanceRatePct != null && Number.isFinite(Number(liveSignals.attendanceRatePct))
  const hasGpa = liveSignals.gpaScore9 != null && Number.isFinite(Number(liveSignals.gpaScore9))

  const insights = []
  if (dropout.isRisk || dropout.riskLevel === 'HIGH' || dropout.riskLevel === 'MEDIUM') {
    insights.push(
      cleanBusinessText(dropout.recommendedAction)
      || 'Cần liên hệ phụ huynh ngay trong tuần này để hỗ trợ lịch học bù và tháo gỡ vướng mắc.'
    )
  }
  if (retProb < 75) {
    insights.push(
      cleanBusinessText(retention.recommendedAction)
      || 'Nên trao đổi lộ trình lớp tiếp theo với phụ huynh trước khi kết thúc khóa 2 tuần.'
    )
  }
  if (insights.length === 0) {
    if (isColdStart || !hasAttendance) {
      insights.push(
        `Học viên mới chưa có dữ liệu điểm danh và lịch sử học phí đầy đủ — hệ thống đang áp dụng mức khởi đầu an toàn (khả năng học tiếp đạt ${retProb}%), nên theo sát 2 tuần đầu để hỗ trợ kịp thời.`
      )
    } else {
      insights.push(
        `Học viên có chuyên cần ${liveSignals.attendanceRatePct}% và mức gắn bó tốt (khả năng học tiếp đạt ${retProb}%) — tiếp tục duy trì phản hồi định kỳ cho phụ huynh.`
      )
    }
  }

  const techItems = [
    {
      label: 'Dữ liệu đầu vào trực tiếp từ hồ sơ hiện hành',
      value: `Chuyên cần: ${hasAttendance ? `${liveSignals.attendanceRatePct}%` : 'Chưa có dữ liệu điểm danh'} · Vắng liên tiếp: ${liveSignals.consecutiveAbsences ?? 0} buổi · Điểm quy đổi: ${hasGpa ? `${liveSignals.gpaScore9}/9.0` : 'Chưa có bài kiểm tra'} · Chu kỳ trễ phí: ${liveSignals.overdueCycles ?? 0} · Thời gian học: ${liveSignals.tenureMonths ?? 1} tháng`,
    },
    { label: 'Phiên bản phân tích Tái đăng ký', value: retention.modelVersion || 'Logistic Regression' },
    { label: 'Phiên bản cảnh báo Nghỉ học', value: dropout.modelVersion || 'Logistic Regression' },
    { label: 'Trạng thái hồ sơ', value: isColdStart ? 'Học viên mới (chưa phát sinh đủ dữ liệu điểm danh & học phí, áp dụng ngưỡng khởi đầu an toàn)' : 'Đủ lịch sử điểm danh & học phí' },
  ]

  const headerSubtitle = hasAttendance
    ? `Tự động cập nhật từ chuyên cần (${liveSignals.attendanceRatePct}%), điểm số và tình trạng học phí thực tế của học viên`
    : 'Chưa có dữ liệu điểm danh hoặc lịch sử học phí — đánh giá sẽ tự động cập nhật khi học viên phát sinh buổi học'

  return (
    <Card>
      <CardHead
        title={uiT("Đánh giá duy trì & Nguy cơ nghỉ học")}
        sub={headerSubtitle}
      >
        <div className="u-row" style={{ gap: 8, flexWrap: 'wrap' }}>
          {isColdStart && <Chip tone="sky">{uiT("Học viên mới · Đang tích lũy lịch sử")}</Chip>}
          <Chip tone={available ? 'green' : 'amber'}>
            {available ? uiT("Cập nhật theo hồ sơ sống") : uiT("Đánh giá theo quy tắc nội bộ")}
          </Chip>
          <TechDetailsButton
            title={uiT("Chi tiết kỹ thuật — Hồ sơ {0}", undefined, { "0": liveSignals.studentCode || '' })}
            items={techItems}
          />
          <Btn size="sm" variant="ghost" icon={RefreshCw} disabled={loading} onClick={onRefresh}>
            {loading ? uiT("Đang cập nhật…") : uiT("Cập nhật đánh giá")}
          </Btn>
        </div>
      </CardHead>

      {!available && fallbackReason && (
        <p className="u-faint" style={{ margin: '0 0 12px', fontSize: 12.5 }}>
          {uiT(cleanBusinessText(fallbackReason))}
        </p>
      )}

      <div className="u-grid u-grid--2" style={{ gap: 14 }}>
        {/* Cột 1: Theo dõi Tái đăng ký */}
        <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 12, padding: 14, display: 'grid', gap: 10 }}>
          <div className="u-row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
            <strong style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 14 }}>
              <ShieldCheck size={16} style={{ color: 'var(--primary)' }} />{uiT("Khả năng tái đăng ký khóa tiếp")}</strong>
            <Chip tone={retInfo.tone}>{uiT(retInfo.label)}</Chip>
          </div>

          <div className="u-row" style={{ gap: 12, alignItems: 'center' }}>
            <div style={{ flex: 1 }}>
              <Progress value={retProb} color={retInfo.color} label={uiT("Khả năng tái đăng ký")} />
            </div>
            <strong style={{ fontSize: 18, color: retInfo.color }}>{retProb}%</strong>
          </div>

          {Array.isArray(retention.reasons) && retention.reasons.length > 0 && (
            <div style={{ fontSize: 12.5 }}>
              <strong style={{ display: 'block', marginBottom: 4, color: '#334155' }}>{uiT("Yếu tố ghi nhận:")}</strong>
              <ul style={{ margin: 0, paddingLeft: 18, display: 'grid', gap: 3, color: '#475569' }}>
                {retention.reasons.slice(0, 3).map((reason, idx) => (
                  <li key={`ret-${idx}`}>{uiT(cleanBusinessText(reason))}</li>
                ))}
              </ul>
            </div>
          )}

          {liveSignals.studentCode && (
            <div className="u-row" style={{ justifyContent: 'flex-end', marginTop: 'auto' }}>
              <Btn
                size="sm"
                variant="soft"
                icon={MessageSquare}
                onClick={() => navigate('/thongbao/soan', { state: { studentCode: liveSignals.studentCode } })}
              >{uiT("Nhắn tin tư vấn phụ huynh")}</Btn>
            </div>
          )}
        </div>

        {/* Cột 2: Cảnh báo sớm Nguy cơ nghỉ học */}
        <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 12, padding: 14, display: 'grid', gap: 10 }}>
          <div className="u-row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
            <strong style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 14 }}>
              <TriangleAlert size={16} style={{ color: dropColor }} />{uiT("Mức nguy cơ nghỉ học giữa khóa")}</strong>
            <Chip tone={dropInfo.tone}>{uiT(dropInfo.label)}</Chip>
          </div>

          <div className="u-row" style={{ gap: 12, alignItems: 'center' }}>
            <div style={{ flex: 1 }}>
              <Progress value={dropProb} color={dropColor} label={uiT("Nguy cơ nghỉ học")} />
            </div>
            <strong style={{ fontSize: 18, color: dropColor }}>{dropProb}%</strong>
          </div>

          {Array.isArray(dropout.reasons) && dropout.reasons.length > 0 && (
            <div style={{ fontSize: 12.5 }}>
              <strong style={{ display: 'block', marginBottom: 4, color: '#334155' }}>{uiT("Dấu hiệu theo dõi:")}</strong>
              <ul style={{ margin: 0, paddingLeft: 18, display: 'grid', gap: 3, color: '#475569' }}>
                {dropout.reasons.slice(0, 3).map((reason, idx) => (
                  <li key={`drop-${idx}`}>{uiT(cleanBusinessText(reason))}</li>
                ))}
              </ul>
            </div>
          )}

          {Array.isArray(dropout.interventions) && dropout.interventions.length > 0 && (
            <div style={{ background: '#fff', border: '1px solid #cbd5e1', borderRadius: 8, padding: '8px 10px', fontSize: 12 }}>
              <strong style={{ display: 'block', marginBottom: 3 }}>{uiT("Phương án giảm rủi ro hiệu quả nhất:")}</strong>
              <div className="u-row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 6 }}>
                <span>{uiT(cleanBusinessText(dropout.interventions[0].intervention))}</span>
                <Chip tone="green">{uiT("Giảm")}{' '}{dropout.interventions[0].risk_reduction_pct}%</Chip>
              </div>
            </div>
          )}
        </div>
      </div>

      <ActionInsightBox
        items={insights}
        tone={dropout.riskLevel === 'HIGH' || retention.priorityLevel === 'HIGH' ? 'amber' : 'teal'}
      />
    </Card>
  )
}
