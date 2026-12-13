import { downloadText } from '../../../../common/format'

export const ROLE_LABEL = { lecturer: 'Giảng viên', assistant: 'Trợ giảng' }
export const WORK_LABEL = { PRESENT: 'Có mặt', LATE: 'Đi muộn', ABSENT: 'Vắng', SUBSTITUTE: 'Dạy thay', CANCELLED: 'Buổi bị hủy' }
export const hoursText = (hours = 0) => `${Number(hours).toLocaleString('vi-VN', { maximumFractionDigits: 2 })} giờ`
export const minutesText = (minutes = 0) => {
  const count = Math.max(0, Math.round(Number(minutes) || 0))
  const hours = Math.floor(count / 60), remainder = count % 60
  return hours ? `${hours} giờ${remainder ? ` ${remainder} phút` : ''}` : `${remainder} phút`
}
export function payrollStatus(row) {
  if (row.status === 'PAID') return 'Đã thanh toán'
  if (row.status === 'APPROVED') return 'Đã duyệt · Chưa thanh toán'
  if (row.legacy) return 'Cần đối soát bảng lương theo buổi'
  if (row.pendingCount) return `Chờ duyệt ${row.pendingCount} buổi`
  if (!row.monthHours) return 'Chưa có giờ được duyệt'
  return 'Chờ duyệt lương'
}
export function exportPayrollCsv(filename, rows) {
  const cell = (value) => {
    const raw = value == null ? '' : String(value)
    const safe = typeof value === 'number' ? raw : (/^[\s]*[=+\-@\t\r]/.test(raw) ? `'${raw}` : raw)
    return `"${safe.replaceAll('"', '""')}"`
  }
  downloadText(filename, rows.map((row) => row.map(cell).join(',')).join('\r\n'))
}
