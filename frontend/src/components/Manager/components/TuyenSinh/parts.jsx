import { Sparkles } from 'lucide-react'
import { Btn, Chip, Notice } from '../../../../common/ui'

export const Conf = ({ value }) => <Chip tone="sky">{value == null ? 'Chưa xác thực độ tin cậy' : `Độ tin cậy ${value}%`}</Chip>

export function AdmissionsStatus({ data }) {
  if (data.loading) return <Notice tone="blue" title="Đang tải dữ liệu tuyển sinh…" />
  if (data.error) return <Notice tone="red" title="Chưa tải được dữ liệu tuyển sinh"><p>{data.error}</p><Btn size="sm" onClick={() => data.refresh().catch(() => {})}>Thử lại</Btn></Notice>
  const status = data.DATA_STATUS
  if (!status) return null
  const published = status.published_scopes?.length > 0
  const asOf = /^\d{4}-\d{2}-\d{2}$/.test(status.data_as_of ?? '')
    ? status.data_as_of.split('-').reverse().join('/') : status.data_as_of
  return (
    <Notice tone={published ? 'blue' : 'amber'} title={published ? 'Số liệu ghi nhận và dự báo đã lưu' : 'Đã có số liệu hoạt động; chưa có kết quả dự báo'}>
      <p>{published ? 'Các dự báo được hiển thị theo những kỳ đã lưu.' : status.real_data_only ? 'Cần bổ sung đầy đủ lịch sử ghi danh để lập dự báo tuyển sinh mới.' : status.forecast_reason}</p>
      <p>{status.completed_enrollments} học viên được ghi nhận hoàn thành khóa.{asOf ? ` Kỳ báo cáo đến ${asOf}.` : ''}</p>
    </Notice>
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
      <div><strong>{title}</strong><small>{why}</small></div>
      <div className="u-row">
        <Conf value={conf} />
        <Btn variant="soft" size="md" to={to}>{label}</Btn>
      </div>
    </div>
  )
}
