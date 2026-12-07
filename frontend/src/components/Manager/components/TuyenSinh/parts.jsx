import { CheckCircle2, Clock3, Sparkles } from 'lucide-react'
import { Btn, Chip, Notice } from '../../../../common/ui'
import { cleanBusinessText } from '../../../../common/aiCopy'

export const Conf = ({ value }) => (
  <Chip tone="sky">
    {value == null ? 'Đang cập nhật độ chính xác' : `Độ chính xác ước tính: ${value}%`}
  </Chip>
)

export function AdmissionsStatus({ data, extra = null }) {
  if (data.loading) return <Notice tone="blue" title="Đang tải dữ liệu tuyển sinh và dự báo…" />
  if (data.error) {
    return (
      <Notice tone="red" title="Chưa tải được dữ liệu tuyển sinh">
        <p>{data.error}</p>
        <Btn size="sm" onClick={() => data.refresh().catch(() => {})}>Thử lại</Btn>
      </Notice>
    )
  }
  const status = data.DATA_STATUS
  if (!status) return null
  const asOf = /^\d{4}-\d{2}-\d{2}$/.test(status.data_as_of ?? '')
    ? status.data_as_of.split('-').reverse().join('/') : status.data_as_of
  const live = Boolean(status.ai_service_available)

  return (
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
        background: live ? '#f0f9ff' : '#fffbeb',
        border: `1px solid ${live ? '#bae6fd' : '#fde68a'}`,
        color: live ? '#0c4a6e' : '#92400e',
      }}
    >
      <div className="u-row" style={{ gap: 8, flexWrap: 'wrap' }}>
        {live ? <CheckCircle2 size={15} /> : <Clock3 size={15} />}
        <span>
          {live
            ? `Dữ liệu cập nhật đến ${asOf || 'kỳ gần nhất'} • Sẵn sàng hỗ trợ lập kế hoạch vận hành`
            : `Đang hiển thị số liệu ghi nhận đến ${asOf || 'kỳ gần nhất'} • Chế độ dự phòng nội bộ`}
        </span>
      </div>
      {extra}
    </div>
  )
}

export function RetentionTarget({ value }) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < 0 || value > 100) return null
  return <span className="u-bad" style={{ fontSize: 10.8, fontWeight: 700 }}>Mục tiêu {value}% (vạch đỏ)</span>
}

export const retentionEmptyMessage = (status) => [
  status?.retention_reason ?? 'Chưa có lịch sử hoàn thành khóa và đăng ký khóa tiếp theo để tính tỷ lệ.',
  'Cần mã học viên, mã khóa, ngày hoàn thành khóa và ngày đăng ký khóa tiếp theo.',
].join(' ')

export const dropoutEmptyMessage = (status) => [
  status?.dropout_history_reason ?? 'Chưa có lịch sử nghỉ học theo tháng để tính xu hướng.',
  'Cần mã học viên, trạng thái nghỉ học và ngày hiệu lực; bảo lưu hoặc chuyển lớp không được tính là nghỉ học.',
].join(' ')

// Hàng đề xuất có nút hành động (điều hướng sang trang liên quan)
export function ActionRow({ title, why, conf, label, to }) {
  return (
    <div className="ts-ai">
      <span className="u-iconcircle"><Sparkles size={14} /></span>
      <div><strong>{cleanBusinessText(title)}</strong><small>{cleanBusinessText(why)}</small></div>
      <div className="u-row">
        <Conf value={conf} />
        <Btn variant="soft" size="md" to={to}>{label}</Btn>
      </div>
    </div>
  )
}
