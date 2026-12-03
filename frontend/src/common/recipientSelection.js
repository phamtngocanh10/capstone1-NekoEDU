export function selectRecipientStudents(students, { target, names = '', classIds = [] }) {
  if (target === 'all') return { students, unresolved: [] }
  if (target === 'class') return { students: students.filter((student) => student.classIds?.some((id) => classIds.includes(id))), unresolved: [] }
  const selected = new Map()
  const unresolved = []
  for (const value of names.split(',').map((s) => s.trim()).filter(Boolean)) {
    const key = value.toLocaleLowerCase('vi')
    const matches = students.filter((s) => s.studentCode.toLocaleLowerCase('vi') === key || s.name.toLocaleLowerCase('vi') === key)
    if (matches.length !== 1) unresolved.push(value)
    else selected.set(matches[0].studentId, matches[0])
  }
  return { students: [...selected.values()], unresolved }
}

export function credentialsCsv(credentials) {
  const cell = (value) => `"${String(value ?? '').replaceAll('"', '""')}"`
  return '\uFEFF' + [['Mã học viên', 'Tài khoản', 'Mật khẩu'], ...credentials.map((s) => [s.studentCode, s.username, s.password])].map((row) => row.map(cell).join(',')).join('\r\n')
}
