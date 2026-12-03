export const recipientStatusLabel = (status) => ({
  READY: 'Có tài khoản nhận', MISSING_ACCOUNT: 'Chưa có tài khoản nhận',
  BLOCKED: 'Tài khoản bị khóa hoặc thu hồi', USERNAME_CONFLICT: 'Trùng tên đăng nhập cần kiểm tra',
})[status] ?? 'Chưa kiểm tra tài khoản nhận'

export function tuitionRecipient(coverage, studentId) {
  return coverage?.students?.find((student) => String(student.studentId) === String(studentId)) ?? null
}

export function tuitionReminderFeedback(result, name) {
  const created = result?.created_count
  const existing = result?.already_unread_count
  const recipients = result?.recipient_count
  if (result?.channel !== 'IN_APP' || result?.delivery_status !== 'SENT'
    || ![created, existing, recipients].every((value) => Number.isInteger(value) && value >= 0)
    || created + existing !== recipients) {
    return 'Máy chủ đã xử lý yêu cầu; chưa xác nhận được số thông báo trong ứng dụng. Hãy tải lại để kiểm tra.'
  }
  if (!recipients) return `Chưa có tài khoản nhận thông báo hoạt động cho ${name}; chưa gửi nhắc học phí.`
  if (!created) return `Đã có ${existing} thông báo nhắc ${name} chưa được đọc; không tạo thông báo trùng.`
  return `Đã tạo ${created} thông báo nhắc học phí trong ứng dụng cho ${name}${existing ? `; ${existing} thông báo chưa đọc đã có sẵn` : ''}.`
}

export function coverageReady(coverage) {
  return Array.isArray(coverage?.students) && coverage.students.length > 0
    && coverage.students.every((student) => student.status === 'READY' && student.recipientCount > 0)
}
