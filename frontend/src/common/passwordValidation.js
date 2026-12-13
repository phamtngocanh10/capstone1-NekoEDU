export function passwordStrength(password) {
  if (!password) return { score: 0, label: '', color: '#a13e36' }
  let score = Number(password.length >= 8)
    + Number(/[a-z]/.test(password) && /[A-Z]/.test(password))
    + Number(/\d/.test(password)) + Number(/[^A-Za-z0-9]/.test(password))
  score = password.length < 8 ? 1 : Math.max(1, score)
  return { score, label: ['', 'Yếu', 'Trung bình', 'Khá mạnh', 'Mạnh'][score],
    color: score === 4 ? '#21755c' : score === 1 ? '#a13e36' : '#89541f' }
}

export function passwordError(current, next, confirm) {
  if (!current) return 'Vui lòng nhập mật khẩu hiện tại.'
  if (next.length < 8) return 'Mật khẩu mới cần tối thiểu 8 ký tự.'
  if (new TextEncoder().encode(next).length > 72) return 'Mật khẩu mới không được vượt quá 72 byte.'
  if (next === current) return 'Mật khẩu mới phải khác mật khẩu hiện tại.'
  if (next !== confirm) return 'Mật khẩu xác nhận chưa khớp.'
  return ''
}
