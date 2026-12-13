import { CheckCircle2, Clock3, Sparkles } from 'lucide-react'
import { Btn, Chip, Notice } from '../../../../common/ui'
import { cleanBusinessText } from '../../../../common/aiCopy'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


export const Conf = ({ value }) => { const { t: uiT } = useUiLanguage(); return ((
  <Chip tone="sky">
    {value == null ? uiT("Đang cập nhật độ chính xác") : uiT("Độ chính xác ước tính: {0}%", undefined, { "0": value })}
  </Chip>
)); }

export function AdmissionsStatus({ data, extra = null }) {
  const { t: uiT } = useUiLanguage()

  if (data.loading) return <Notice tone="blue" title={uiT("Đang tải dữ liệu tuyển sinh và dự báo…")} />
  if (data.error) {
    return (
      <Notice tone="red" title={uiT("Chưa tải được dữ liệu tuyển sinh")}>
        <p>{uiT(data.error)}</p>
        <Btn size="sm" onClick={() => data.refresh().catch(() => {})}>{uiT("Thử lại")}</Btn>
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
            ? uiT("Dữ liệu cập nhật đến {0} • Sẵn sàng hỗ trợ lập kế hoạch vận hành", undefined, { "0": asOf || uiT("kỳ gần nhất") })
            : status.ai_using_saved_forecast
              ? uiT("Kết nối dự báo tạm gián đoạn • Đang dùng dự báo hợp lệ gần nhất ({0})", undefined, { "0": Object.values(status.ai_saved_forecast_at || {}).map(value => new Date(value).toLocaleString('vi-VN')).join(' / ') })
              : uiT("Đang hiển thị số liệu ghi nhận đến {0} • Chế độ dự phòng nội bộ", undefined, { "0": asOf || uiT("kỳ gần nhất") })}
        </span>
      </div>
      {extra}
    </div>
  )
}

export function RetentionTarget({ value }) {
  const { t: uiT } = useUiLanguage()

  if (typeof value !== 'number' || !Number.isFinite(value) || value < 0 || value > 100) return null
  return <span className="u-bad" style={{ fontSize: 10.8, fontWeight: 700 }}>{uiT("Mục tiêu")}{' '}{value}{uiT("% (vạch đỏ)")}</span>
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
  const { t: uiT } = useUiLanguage()

  return (
    <div className="ts-ai">
      <span className="u-iconcircle"><Sparkles size={14} /></span>
      <div><strong>{uiT(cleanBusinessText(title))}</strong><small>{uiT(cleanBusinessText(why))}</small></div>
      <div className="u-row">
        <Conf value={conf} />
        <Btn variant="soft" size="md" to={to}>{uiT(label)}</Btn>
      </div>
    </div>
  )
}
