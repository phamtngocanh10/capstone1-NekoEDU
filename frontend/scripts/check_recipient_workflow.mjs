// Local render/selection checks only. No account creation or message sends.
import assert from 'node:assert/strict'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { selectRecipientStudents, credentialsCsv } from '../src/common/recipientSelection.js'
import { coverageReady, tuitionReminderFeedback } from '../src/components/Manager/components/HocPhi/tuitionReminderState.js'

const students = [
  { studentId: 1, studentCode: 'HS001', name: 'Nguyễn An', classIds: [1, 2], status: 'READY', recipientCount: 1 },
  { studentId: 2, studentCode: 'HS002', name: 'Trần Bình', classIds: [2], status: 'MISSING_ACCOUNT', recipientCount: 0 },
  { studentId: 3, studentCode: 'HS003', name: 'Nguyễn An', classIds: [3], status: 'BLOCKED', recipientCount: 0 },
]
assert.deepEqual(selectRecipientStudents(students, { target: 'class', classIds: [1, 2] }).students.map((s) => s.studentId), [1, 2])
assert.deepEqual(selectRecipientStudents(students, { target: 'student', names: 'hs001, HS001, Trần Bình' }).students.map((s) => s.studentId), [1, 2])
assert.deepEqual(selectRecipientStudents(students, { target: 'student', names: 'Nguyễn An, UNKNOWN' }).unresolved, ['Nguyễn An', 'UNKNOWN'])
assert.equal(selectRecipientStudents(students, { target: 'all' }).students.length, 3)
assert.equal(selectRecipientStudents(students, { target: 'class', classIds: [] }).students.length, 0)
assert.equal(coverageReady({ students }), false)
assert.equal(coverageReady({ students: [students[0]] }), true)
assert.equal(coverageReady({ students: [] }), false)
assert.match(tuitionReminderFeedback({ channel: 'IN_APP', delivery_status: 'SENT', created_count: 1, already_unread_count: 0, recipient_count: 1 }, 'An'), /Đã tạo 1/)
assert.match(tuitionReminderFeedback({ channel: 'IN_APP', delivery_status: 'SENT', created_count: 0, already_unread_count: 1, recipient_count: 1 }, 'An'), /không tạo thông báo trùng/)
assert.match(tuitionReminderFeedback({ channel: 'EMAIL', delivery_status: 'PENDING', created_count: 1 }, 'An'), /chưa xác nhận/)
const csv = credentialsCsv([{ studentCode: 'HS001', username: 'hs001', password: 'secret"once' }])
assert.match(csv, /"secret""once"/)
assert.ok(!csv.includes('undefined'))

const server = await createServer({ server: { middlewareMode: true, ws: false }, appType: 'custom' })
try {
  const { default: Panel } = await server.ssrLoadModule('/src/common/RecipientAccountsPanel.jsx')
  const render = (props) => renderToStaticMarkup(React.createElement(Panel, { students, ...props }))
  const missing = render({ studentIds: [2] })
  assert.match(missing, /Cấp tài khoản cho 1 học viên/)
  assert.ok(!missing.includes('Nguyễn An'), 'Unselected students must never enter the provisioning review')
  const ready = render({ studentIds: [1] })
  assert.ok(ready.includes('1/1') && !ready.includes('Cấp tài khoản cho'))
  assert.match(render({ studentIds: [3] }), /Tài khoản đang bị khóa/)
  assert.match(render({ studentIds: [], loading: true }), /Đang kiểm tra tài khoản/)
  const { normalizeUser } = await server.ssrLoadModule('/src/api/auth.js')
  assert.equal(normalizeUser({ id: 1, role: { code: 'STUDENT_PARENT' } }).role, 'StudentParent')
  assert.equal(normalizeUser({ id: 1, role: { code: 'MANAGER' } }).role, 'Manager')
  assert.throws(() => normalizeUser({ id: 1, role: { code: 'UNKNOWN' } }))
  console.log('PASS: exact selected recipients, class/student dedupe, ambiguous identities rejected, account readiness, truthful reminder feedback, one-time credential CSV, selected-only onboarding render and StudentParent auth.')
} finally { await server.close() }
