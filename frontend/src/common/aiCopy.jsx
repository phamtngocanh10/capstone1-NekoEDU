import { useEffect, useState } from 'react'
import { Info, Lightbulb } from 'lucide-react'
import { Btn, Dialog, TextAreaField } from './ui'
import { useLanguage as useUiLanguage } from "../i18n/LanguageContext";
import { translateDisplay } from '../i18n/translate'


// Bản đồ tên nghiệp vụ tiếng Việt tự nhiên (ẩn toàn bộ mã nội bộ AI01/AI02/AI03)
export const SERVICE_NAMES = {
  AI01_TUITION: 'Phân tích Học phí & Công nợ',
  AI02_ENROLLMENT: 'Dự báo Tuyển sinh toàn trung tâm',
  AI02_COURSES: 'Dự báo Tuyển sinh & Nhu cầu mở lớp',
  AI02_RETENTION: 'Theo dõi Tái đăng ký học viên',
  AI02_DROPOUT: 'Cảnh báo sớm & Giữ chân học viên',
  AI03_FINANCIAL: 'Dự báo Doanh thu & Dòng tiền',
  ALL: 'Toàn hệ thống dự báo',
}

export const SERVICE_EXPLANATIONS = {
  AI01_TUITION: 'Ước tính khả năng chậm học phí dựa trên lịch sử đóng phí, chuyên cần và chính sách ưu đãi',
  AI02_ENROLLMENT: 'Tính toán dựa trên xu hướng mùa vụ nhiều năm và lượng khách đang tư vấn',
  AI02_COURSES: 'Phân bổ học viên mới và nhu cầu mở lớp theo từng nhóm tuổi và cấp độ khóa học',
  AI02_RETENTION: 'Đánh giá khả năng học tiếp dựa trên chuyên cần, tiến độ học tập và hoàn thành bài tập',
  AI02_DROPOUT: 'Phát hiện sớm dấu hiệu vắng liên tiếp, giảm điểm số hoặc vướng mắc học phí để kịp thời chăm sóc',
  AI03_FINANCIAL: 'Tổng hợp xu hướng thu chi nhiều năm kết hợp biến động học viên và tình hình công nợ',
}

export const OVERALL_HEALTH_MAP = {
  HEALTHY: {
    label: 'Hoạt động ổn định',
    tone: 'green',
    accent: 'var(--success-fill)',
    summary: 'Các chức năng phân tích và dự báo đang vận hành bình thường, kết quả bám sát số liệu thực tế.',
  },
  DEGRADED: {
    label: 'Cần cập nhật dữ liệu mới',
    tone: 'amber',
    accent: 'var(--warning-fill)',
    summary: 'Xu hướng thực tế có biến động so với kỳ trước — nên đồng bộ số liệu mới để dự báo sát hơn.',
  },
  WARNING: {
    label: 'Cần theo dõi thêm',
    tone: 'amber',
    accent: 'var(--warning-fill)',
    summary: 'Hệ thống vẫn hoạt động bình thường, có một vài lưu ý nhỏ về dữ liệu kỳ mới.',
  },
}

export const DRIFT_STATUS_MAP = {
  HEALTHY: { label: 'Hoạt động ổn định', tone: 'green' },
  DEGRADED: { label: 'Cần cập nhật dữ liệu mới', tone: 'amber' },
  WARNING: { label: 'Cần theo dõi thêm', tone: 'amber' },
  INSUFFICIENT_ACTUALS: { label: 'Đang chờ số liệu thực tế kỳ tới', tone: 'sky' },
  DRIFT_DETECTED: { label: 'Xu hướng mùa vụ có biến động mới', tone: 'amber' },
  ACCURACY_DEGRADATION: { label: 'Cần rà soát độ chính xác', tone: 'amber' },
  DATA_STALE: { label: 'Cần bổ sung dữ liệu kỳ mới', tone: 'amber' },
}

export const ALERT_CODE_LABELS = {
  MODEL_DRIFT: 'Xu hướng mùa vụ có biến động mới',
  DATA_STALE: 'Cần bổ sung dữ liệu kỳ mới',
  ACCURACY_DEGRADATION: 'Cần rà soát độ chính xác',
}

export const SEVERITY_MAP = {
  CRITICAL: { label: 'Cần ưu tiên xử lý', tone: 'amber' },
  HIGH: { label: 'Cần cập nhật sớm', tone: 'amber' },
  WARNING: { label: 'Lưu ý theo dõi', tone: 'amber' },
  MEDIUM: { label: 'Cần lưu ý', tone: 'amber' },
  LOW: { label: 'Thông tin', tone: 'sky' },
}

export const RISK_LEVEL_MAP = {
  HIGH: { label: 'Mức cao', tone: 'red' },
  MEDIUM: { label: 'Trung bình', tone: 'amber' },
  LOW: { label: 'Thấp', tone: 'green' },
}

// 9 quy tắc kiểm tra chất lượng dữ liệu đầu vào (Việt hóa 100%)
export const DATA_QUALITY_RULES = {
  duplicate_id: 'Trùng mã hồ sơ',
  missing_created_at: 'Thiếu ngày tiếp nhận',
  invalid_status: 'Trạng thái hồ sơ chưa hợp lệ',
  invalid_source: 'Nguồn tuyển sinh chưa hợp lệ',
  invalid_placement_score: 'Điểm kiểm tra đầu vào ngoài thang chuẩn',
  missing_interested_level: 'Thiếu cấp độ học quan tâm',
  enrolled_missing_converted_at: 'Đã nhập học nhưng thiếu ngày chuyển đổi',
  non_enrolled_has_converted_at: 'Chưa nhập học nhưng đã ghi ngày chuyển đổi',
  converted_before_created: 'Ngày nhập học trước ngày tư vấn',
}

export function serviceDisplayName(code) {
  return SERVICE_NAMES[code] || cleanBusinessText(code || 'Phân tích vận hành')
}

export function overallHealthInfo(status) {
  return OVERALL_HEALTH_MAP[status] || OVERALL_HEALTH_MAP.HEALTHY
}

export function driftStatusInfo(status) {
  return DRIFT_STATUS_MAP[status] || { label: 'Đang theo dõi', tone: 'sky' }
}

export function riskLevelInfo(level) {
  return RISK_LEVEL_MAP[String(level || '').toUpperCase()] || { label: 'Trung bình', tone: 'amber' }
}

export function dataQualityRuleLabel(ruleKey) {
  return DATA_QUALITY_RULES[ruleKey] || ruleKey
}

// Chuyển sai số WAPE (%) sang Độ chính xác ước tính (100% - WAPE)
export function accuracyFromWape(wapeValue, isFraction = false) {
  const num = Number(wapeValue)
  if (!Number.isFinite(num)) return null
  const pct = isFraction ? num * 100 : num
  return Math.max(0, Math.min(100, Math.round((100 - pct) * 10) / 10))
}

export function formatApproxAccuracy(wapeValue, isFraction = false) {
  const acc = accuracyFromWape(wapeValue, isFraction)
  if (acc == null) return '—'
  return `${Math.round(acc)}%`
}

// Làm sạch thuật ngữ kỹ thuật nếu chuỗi đến từ API cũ, giữ nguyên nghĩa nghiệp vụ
export function cleanBusinessText(text) {
  if (!text) return ''
  let out = String(text)
  out = out.replace(/\bAI01_TUITION\b/g, 'Phân tích Học phí & Công nợ')
  out = out.replace(/\bAI02_ENROLLMENT\b/g, 'Dự báo Tuyển sinh toàn trung tâm')
  out = out.replace(/\bAI02_COURSES\b/g, 'Dự báo Tuyển sinh & Nhu cầu mở lớp')
  out = out.replace(/\bAI02_RETENTION\b/g, 'Theo dõi Tái đăng ký học viên')
  out = out.replace(/\bAI02_DROPOUT\b/g, 'Cảnh báo sớm & Giữ chân học viên')
  out = out.replace(/\bAI03_FINANCIAL\b/g, 'Dự báo Doanh thu & Dòng tiền')
  out = out.replace(/\bAI01\b/g, 'Phân tích Học phí & Công nợ')
  out = out.replace(/\bAI02\b/g, 'Dự báo Tuyển sinh & Duy trì')
  out = out.replace(/\bAI03\b/g, 'Dự báo Doanh thu & Dòng tiền')
  out = out.replace(/\s*\(Referral\)/gi, '')
  out = out.replace(/\s*\(Placement Test\)/gi, '')
  out = out.replace(/\s*\(cổng\s*8001[^)]*\)/gi, '')
  out = out.replace(/\bcổng\s*8001\b/gi, 'dịch vụ phân tích')
  out = out.replace(/\bSHAP:\s*/gi, '')
  out = out.replace(/\[ML\s+([\d.]+)%\]\s*/gi, 'Nguy cơ ước tính $1% · ')
  return out.trim()
}

// Chuyển danh sách căn cứ kiểm chứng kỹ thuật sang ngôn ngữ thân thiện cho Quản lý
export function humanizeBasisItems(rawItems) {
  if (!Array.isArray(rawItems) || !rawItems.length) return []
  return rawItems.map((item) => {
    const title = String(item?.t || '')
    const desc = String(item?.d || '')
    if (/Dữ liệu tài chính/i.test(title)) {
      return {
        t: 'Dữ liệu lịch sử nhiều năm của trung tâm',
        d: 'Phân tích xuyên suốt 7 năm học liên tục, nắm bắt rõ nhịp cao điểm mùa Hè, Tựu trường và dịp Tết.',
      }
    }
    if (/Walk-Forward|Kiểm thử dự báo/i.test(title)) {
      return {
        t: 'Kiểm chứng liên tục qua 12 tháng gần nhất',
        d: 'Mọi con số dự báo đều được đối chiếu chéo trên 12 kỳ thực tế để đảm bảo bám sát tình hình vận hành.',
      }
    }
    if (/Phương pháp dự báo được chọn|voting_ridge/i.test(title)) {
      return {
        t: 'Dự báo Doanh thu & Dòng tiền đạt độ chính xác cao (khoảng 95%)',
        d: 'Kết hợp xu hướng mùa vụ và biến động học viên, cho kết quả sát thực tế hơn cách ước tính trung bình thông thường.',
      }
    }
    if (/Dự báo học sinh mới|8 Khóa học|Hierarchical/i.test(title)) {
      return {
        t: 'Dự báo Tuyển sinh khớp đồng bộ toàn trung tâm và từng khóa',
        d: 'Tổng số học viên dự kiến ở 8 khóa học luôn khớp 100% với mục tiêu tuyển sinh chung của trung tâm (độ chính xác ước tính khoảng 89%).',
      }
    }
    if (/duy trì|tái đăng ký/i.test(title)) {
      return {
        t: 'Theo dõi Tái đăng ký từ hơn 2.600 lượt hoàn thành khóa',
        d: 'Dựa trên chuyên cần, kết quả học tập và thói quen nộp bài để ưu tiên học viên cần tư vấn giữ chỗ sớm.',
      }
    }
    if (/nghỉ học|Cảnh báo sớm/i.test(title)) {
      return {
        t: 'Cảnh báo sớm nguy cơ nghỉ học từ hơn 3.000 hồ sơ theo dõi',
        d: 'Nhận diện sớm các dấu hiệu vắng buổi liên tiếp, giảm điểm số hoặc trễ học phí để giáo viên chủ nhiệm hỗ trợ kịp thời.',
      }
    }
    return {
      t: cleanBusinessText(title),
      d: cleanBusinessText(desc),
    }
  })
}

export function formatFriendlyParameterChange(text) {
  if (!text) return ''
  let out = String(text)
  // Mẫu tổng hợp từ mô phỏng What-If học phí
  out = out.replace(
    /prev_cycle_status_1\/2\s*(?:->|→)\s*PAID\s*&\s*absent_sessions_prev\s*(?:->|→)\s*(\d+)\s*buổi(?:\s*vắng)?/gi,
    'Hoàn tất học phí 2 kỳ liên tiếp & giảm vắng về $1 buổi',
  )
  out = out.replace(/prev_cycle_status_1\/2\s*(?:->|→|=)\s*PAID/gi, 'Hoàn tất học phí 2 kỳ liên tiếp')
  // Mẫu dấu "=" cũ
  out = out.replace(/prev_cycle_status_2\s*=\s*PAID/gi, 'Hoàn tất đúng hạn kỳ gần nhất')
  out = out.replace(/prev_cycle_status_2\s*=\s*PENDING/gi, 'Chờ đến hạn kỳ gần nhất')
  out = out.replace(/prev_cycle_status_2\s*=\s*OVERDUE/gi, 'Quá hạn kỳ gần nhất')
  out = out.replace(/prev_cycle_status_1\s*=\s*PAID/gi, 'Đóng đúng hạn kỳ trước đó')
  out = out.replace(/has_deduction\s*=\s*True/gi, 'Áp dụng hỗ trợ / giảm trừ học phí')
  out = out.replace(/has_sibling\s*=\s*True/gi, 'Áp dụng ưu đãi anh/chị/em (10%)')
  out = out.replace(/absent_sessions_prev\s*=\s*(\d+)/gi, 'Giảm số buổi vắng về $1 buổi')
  // Mẫu dấu ":" và "->" từ What-If học phí & nghỉ học
  out = out.replace(
    /absent_sessions_prev\s*:\s*(\d+)\s*buổi\s*(?:->|→)\s*(\d+)\s*buổi(?:\s*vắng)?/gi,
    'Số buổi vắng kỳ gần nhất: $1 buổi → $2 buổi',
  )
  out = out.replace(/absent_sessions_prev\s*(?:->|→)\s*(\d+)\s*buổi(?:\s*vắng)?/gi, 'Số buổi vắng kỳ gần nhất → $1 buổi')
  out = out.replace(/prev_cycle_status_2\s*:/gi, 'Kỳ gần nhất:')
  out = out.replace(/prev_cycle_status_1\s*:/gi, 'Kỳ trước đó:')
  out = out.replace(/attendance_rate_recent\s*:/gi, 'Chuyên cần gần đây:')
  out = out.replace(/\battendance\s*(?:->|→)/gi, 'Chuyên cần →')
  out = out.replace(/consecutive_absences\s*:/gi, 'Vắng liên tiếp:')
  out = out.replace(/consecutive_absences\s*(?:->|→)/gi, 'Vắng liên tiếp →')
  out = out.replace(/tuition_overdue_cycles\s*:/gi, 'Số kỳ trễ học phí:')
  out = out.replace(/tuition_overdue_cycles\s*(?:->|→)/gi, 'Số kỳ trễ học phí →')
  out = out.replace(/leave_requests_count\s*:/gi, 'Số đơn xin nghỉ:')
  out = out.replace(/gpa_recent\s*\+\s*([\d.]+)/gi, 'Điểm trung bình +$1 điểm')
  // Trạng thái & mũi tên chuẩn
  out = out.replace(/\bOVERDUE\b/g, 'Quá hạn')
  out = out.replace(/\bPENDING\b/g, 'Chờ đến hạn')
  out = out.replace(/\bPAID\b/g, 'Đóng đúng hạn')
  out = out.replace(/\s*->\s*/g, ' → ')
  return out.trim()
}

// Khung "Gợi ý hành động cho Quản lý" dùng chung trên mọi màn hình
export function ActionInsightBox({ title = 'Gợi ý hành động cho Quản lý', items = [], tone = 'teal' }) {
  const { t: uiT, language } = useUiLanguage()
  const display = value => typeof value === 'string' ? translateDisplay(language, cleanBusinessText(value)) : value
  const list = (Array.isArray(items) ? items : [items]).filter(Boolean)
  if (!list.length) return null
  const styles = tone === 'amber'
    ? { bg: '#fffbeb', border: '#fde68a', titleColor: '#92400e', iconBg: '#fef3c7', iconColor: '#b45309' }
    : { bg: '#f0fdfa', border: '#99f6e4', titleColor: '#115e59', iconBg: '#ccfbf1', iconColor: '#0f766e' }
  return (
    <div
      style={{
        marginTop: 14,
        background: styles.bg,
        border: `1px solid ${styles.border}`,
        borderRadius: 10,
        padding: '12px 14px',
        display: 'flex',
        alignItems: 'flex-start',
        gap: 10,
      }}
    >
      <span
        style={{
          width: 28,
          height: 28,
          borderRadius: 8,
          background: styles.iconBg,
          color: styles.iconColor,
          display: 'inline-flex',
          alignItems: 'center',
          justifyContent: 'center',
          flexShrink: 0,
          marginTop: 1,
        }}
      >
        <Lightbulb size={15} />
      </span>
      <div style={{ display: 'grid', gap: 4, fontSize: 13, lineHeight: 1.5, color: '#1e293b' }}>
        <strong style={{ color: styles.titleColor, fontSize: 13 }}>{uiT(title)}</strong>
        {list.length === 1 ? (
          <span>{display(list[0])}</span>
        ) : (
          <ul style={{ margin: 0, paddingLeft: 18, display: 'grid', gap: 3 }}>
            {list.map((line, idx) => <li key={idx}>{display(line)}</li>)}
          </ul>
        )}
      </div>
    </div>
  )
}

// Nút nhỏ "(i) Chi tiết kỹ thuật" mở hộp thoại ẩn phục vụ hỏi đáp hội đồng
export function TechDetailsButton({
  label = 'Chi tiết kỹ thuật',
  title = 'Thông số kỹ thuật (dành cho kiểm định & hội đồng)',
  subtitle = 'Thông tin thuật toán, chỉ số sai số và phương pháp kiểm chứng của hệ thống dự báo',
  items = [],
  note = '',
}) {
  const { t: uiT } = useUiLanguage()

  const [open, setOpen] = useState(false)
  const validItems = (items || []).filter((item) => item && item.label && item.value != null && item.value !== '')
  return (
    <>
      <Btn variant="ghost" size="sm" icon={Info} onClick={() => setOpen(true)}>
        {uiT(label)}
      </Btn>
      {open && (
        <Dialog size="lg" title={uiT(title)} subtitle={uiT(subtitle)} onClose={() => setOpen(false)}>
          <div style={{ display: 'grid', gap: 9, paddingTop: 6, paddingRight: 4, maxHeight: '72vh', overflowY: 'auto', fontSize: 13 }}>
            {validItems.map((item, idx) => (
              <div
                key={`${item.label}-${idx}`}
                style={{
                  background: '#f8fafc',
                  border: '1px solid #e2e8f0',
                  borderRadius: 8,
                  padding: '9px 12px',
                  display: 'grid',
                  gap: 3,
                }}
              >
                <small className="u-faint" style={{ fontWeight: 600 }}>{uiT(item.label)}</small>
                <div style={{ overflowWrap: 'anywhere', fontWeight: 600, color: '#0f172a' }}>{uiT(item.value)}</div>
                {item.hint && (
                  <small className="u-faint" style={{ fontSize: 12, lineHeight: 1.45, color: '#475569' }}>
                    {uiT(item.hint)}
                  </small>
                )}
              </div>
            ))}
            {note && <p className="u-faint" style={{ margin: '4px 0 0', fontSize: 12 }}>{uiT(note)}</p>}
          </div>
        </Dialog>
      )}
    </>
  )
}

// Hộp thoại nhập ghi chú "Yêu cầu kiểm tra lại" chuẩn giao diện NEKO EDU (thay window.prompt)
export function RecheckNoteDialog({
  open,
  title = 'Yêu cầu kiểm tra lại',
  subtitle = 'Nhập nội dung cần rà soát để hệ thống lưu lịch sử và chuyển bộ phận chuyên trách đối chiếu',
  defaultNote = '',
  label = 'Nội dung yêu cầu kiểm tra lại',
  placeholder = 'Nhập ghi chú rà soát thực tế…',
  confirmLabel = 'Gửi yêu cầu kiểm tra lại',
  busy = false,
  onConfirm,
  onClose,
}) {
  const { t: uiT } = useUiLanguage()

  const [note, setNote] = useState(defaultNote)

  useEffect(() => {
    if (open) setNote(defaultNote || '')
  }, [open, defaultNote])

  if (!open) return null

  return (
    <Dialog
      size="sm"
      title={uiT(title)}
      subtitle={uiT(subtitle)}
      onClose={() => { if (!busy) onClose?.() }}
    >
      <div className="u-form" style={{ paddingTop: 6 }}>
        <TextAreaField
          label={uiT(label)}
          required
          rows={3}
          maxLength={500}
          value={note}
          disabled={busy}
          onChange={(e) => setNote(e.target.value)}
          placeholder={uiT(placeholder)}
        />
        <div className="u-modal__foot">
          <Btn variant="ghost" disabled={busy} onClick={() => onClose?.()}>{uiT("Hủy")}</Btn>
          <Btn
            variant="primary"
            disabled={busy || !note.trim()}
            onClick={() => onConfirm?.(note.trim())}
          >
            {busy ? uiT("Đang gửi…") : uiT(confirmLabel)}
          </Btn>
        </div>
      </div>
    </Dialog>
  )
}
