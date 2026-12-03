// Exercise real Manager payroll UI handlers with controlled hooks and API promises.
// This check performs no network requests or financial/account mutations.
import assert from 'node:assert/strict'
import { createServer } from 'vite'

const slots = [], pendingEffects = []
let cursor = 0
const hooks = {
  useState(initial) {
    const index = cursor++
    if (!(index in slots)) slots[index] = typeof initial === 'function' ? initial() : initial
    return [slots[index], (value) => { slots[index] = typeof value === 'function' ? value(slots[index]) : value }]
  },
  useRef(initial) { const index = cursor++; return slots[index] ??= { current: initial } },
  useEffect(callback, dependencies) {
    const index = cursor++, previous = slots[index]
    if (!previous || dependencies.some((value, position) => !Object.is(value, previous.dependencies[position]))) {
      slots[index] = { dependencies, cleanup: previous?.cleanup }
      pendingEffects.push(() => { slots[index].cleanup?.(); slots[index].cleanup = callback() })
    }
  },
}
const calls = [], notifications = [], changes = []
const fakeApi = Object.fromEntries(['getStaffPayroll', 'updateStaffPayroll', 'confirmStaffSession', 'approveStaffPayroll', 'payStaffPayroll', 'getPayroll', 'getLedger', 'addLedgerEntry', 'encodeFiles', 'sqlDate'].map((name) => [name, (...args) => {
  let resolve, reject
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  calls.push({ name, args, resolve, reject }); return promise
}]))
fakeApi.operationError = (error) => error.message
globalThis.__PAYROLL_HOOKS__ = hooks
globalThis.__PAYROLL_API__ = fakeApi
globalThis.__PAYROLL_NOTIFY__ = (message) => notifications.push(message)
const server = await createServer({ server: { middlewareMode: true, ws: false }, appType: 'custom', plugins: [{
  name: 'payroll-workflow-controlled-hooks', enforce: 'pre',
  resolveId(id) { if (id === 'payroll-workflow-hooks') return '\0payroll-workflow-hooks' },
  load(id) {
    if (id === '\0payroll-workflow-hooks') return 'export const { useState, useRef, useEffect } = globalThis.__PAYROLL_HOOKS__;'
    const path = id.replaceAll('\\', '/')
    if (path.endsWith('/src/api/finance.js')) return 'export const { getStaffPayroll, updateStaffPayroll, confirmStaffSession, approveStaffPayroll, payStaffPayroll, operationError, getPayroll, getLedger, addLedgerEntry, encodeFiles, sqlDate } = globalThis.__PAYROLL_API__;'
    if (path.endsWith('/src/components/Manager/layout/ManagerContext.jsx')) return 'export const useManager = () => ({notify: globalThis.__PAYROLL_NOTIFY__});'
  },
  transform(code, id) { if (/\/ThuChi\/(PayrollDetail|index)\.jsx$/.test(id.replaceAll('\\', '/'))) return code.replace("from 'react'", "from 'payroll-workflow-hooks'") },
}] })

const fixture = (status = 'DRAFT', rate = 100000) => ({
  month: '2026-11', today: '2026-12-01', staff: { id: 3, staffCode: 'GV03', name: 'Giáo viên kiểm tra', role: 'lecturer' },
  payroll: { id: 3, status, basis: 'HOUR', legacy: false, locked: status !== 'DRAFT', monthHours: 1.5, plannedHours: 1.5, approvedMinutes: 90,
    pendingCount: 0, futureCount: 0, rate, bonus: 0, deduction: 0, pay: rate * 1.5, canApprove: status === 'DRAFT', canPay: status === 'APPROVED' },
  sessions: [{ id: 12, date: '2026-11-30', className: 'Kindy A', plannedStart: '17:00', plannedEnd: '18:30', plannedMinutes: 90,
    sessionStatus: 'COMPLETED', isAssigned: true, workStatus: 'PRESENT', actualStart: '17:00', actualEnd: '18:30', actualMinutes: 90,
    approvedAt: '2026-11-30T20:00:00', canConfirm: status === 'DRAFT', needsConfirmation: false }], substituteSessions: [],
})
const flush = async () => { for (let index = 0; index < 10; index++) await Promise.resolve() }
const text = (node) => Array.isArray(node) ? node.map(text).join('') : node?.props ? text(node.props.children) : node == null || typeof node === 'boolean' ? '' : String(node)
const nodes = (node) => Array.isArray(node) ? node.flatMap(nodes) : node?.props ? [node, ...nodes(node.props.children)] : []
const find = (tree, predicate) => { const node = nodes(tree).find(predicate); assert.ok(node, 'Requested control should be rendered'); return node }
const button = (tree, label) => find(tree, (node) => node.type?.name === 'Btn' && text(node.props.children) === label)
const field = (tree, label) => find(tree, (node) => node.props.label === label)
const submit = (tree, name) => find(tree, (node) => node.type === 'form' && node.props.onSubmit.name === name).props.onSubmit({ preventDefault() {} })

try {
  const { default: PayrollDetail } = await server.ssrLoadModule('/src/components/Manager/components/ThuChi/PayrollDetail.jsx')
  const props = { month: '2026-11', staff: fixture().staff, onClose() {}, onChanged: async (change) => changes.push(change) }
  const render = () => { cursor = 0; const tree = PayrollDetail(props); while (pendingEffects.length) pendingEffects.shift()(); return tree }
  render(); assert.equal(calls[0].name, 'getStaffPayroll'); calls[0].resolve(fixture()); await flush()
  let tree = render()
  assert.equal(button(tree, 'Duyệt lương tháng').props.disabled, false)
  assert.equal(calls.length, 1, 'Rendering an assigned session must not approve work automatically')

  field(tree, 'Lương / giờ (VNĐ)').props.onChange({ target: { value: '200000' } }); tree = render()
  assert.equal(button(tree, 'Duyệt lương tháng').props.disabled, true, 'Unsaved monthly rate must block approval')
  submit(tree, 'saveSettings')
  assert.equal(calls[1].name, 'updateStaffPayroll')
  assert.deepEqual(calls[1].args, ['2026-11', 3, { rate: 200000, bonus: 0, deduction: 0, reason: '' }])
  calls[1].resolve(fixture('DRAFT', 200000)); await flush(); tree = render()

  button(tree, 'Duyệt lương tháng').props.onClick(); tree = render()
  const approve = button(tree, 'Xác nhận duyệt lương')
  approve.props.onClick(); approve.props.onClick()
  assert.equal(calls.filter((call) => call.name === 'approveStaffPayroll').length, 1, 'Double click must issue one approval')
  calls.at(-1).resolve(fixture('APPROVED', 200000)); await flush(); tree = render()
  assert.equal(field(tree, 'Lương / giờ (VNĐ)').props.disabled, true, 'Approved amount and rates must be read-only')

  button(tree, 'Ghi nhận thanh toán').props.onClick(); tree = render()
  field(tree, 'Mã giao dịch / số phiếu chi').props.onChange({ target: { value: 'BANK-REFERENCE-01' } }); tree = render()
  const confirm = find(tree, (node) => node.type === 'input' && node.props.type === 'checkbox')
  confirm.props.onChange({ target: { checked: true } }); tree = render()
  submit(tree, 'submitPayment'); submit(tree, 'submitPayment')
  let payments = calls.filter((call) => call.name === 'payStaffPayroll')
  assert.equal(payments.length, 1, 'Double click must issue one actual payment mutation')
  const firstBody = payments[0].args[2]
  assert.match(firstBody.request_id, /^[\w-]{16,80}$/)
  assert.equal(firstBody.date, '2026-12-01'); assert.equal(firstBody.reference, 'BANK-REFERENCE-01')
  assert.equal('amount' in firstBody, false, 'Payment amount must come from locked server payroll')
  payments[0].reject(new Error('Connection interrupted')); await flush(); tree = render()
  submit(tree, 'submitPayment')
  payments = calls.filter((call) => call.name === 'payStaffPayroll')
  assert.equal(payments.length, 2)
  assert.equal(payments[1].args[2].request_id, firstBody.request_id, 'Uncertain response retry must reuse the original idempotency key')
  payments[1].resolve(fixture('PAID', 200000)); await flush(); tree = render()
  assert.equal(nodes(tree).some((node) => node.type?.name === 'Btn' && text(node.props.children) === 'Ghi nhận thanh toán'), false)
  assert.ok(changes.some((change) => change?.paid), 'Successful payment must refresh ledger as well as payroll')
  assert.ok(notifications.length >= 3)
  for (const slot of slots) slot?.cleanup?.()
  slots.length = 0; pendingEffects.length = 0; calls.length = 0
  const baseFixture = fixture()
  Object.assign(baseFixture.payroll, { payModel: 'BASE_PLUS_EXTRA', baseSalary: 6000000, includedClassCount: 4, extraRate: 90000, extraRateConfirmed: true,
    defaultFromStart: true, effectiveFrom: null, extraClassIds: [], baseMinutes: 90, extraMinutes: 0, policyConfirmed: false, policyIssues: ['Chọn đúng 1 lớp vượt'], canApprove: false, rate: null, pay: 6000000 })
  baseFixture.assignedClasses = Array.from({ length: 5 }, (_, index) => ({ id: index + 1, name: `Lớp ${index + 1}`, approvedMinutes: 90 }))
  render(); calls[0].resolve(baseFixture); await flush(); tree = render()
  assert.equal(field(tree, 'Lương cố định / tháng (VNĐ)').props.value, '6000000')
  assert.equal(button(tree, 'Duyệt lương tháng').props.disabled, true)
  assert.equal(nodes(tree).some((node) => node.props.label === 'Ngày bắt đầu áp dụng'), false, 'Confirmed center default must not fabricate an effective date')
  const extraClass = find(tree, (node) => node.type === 'label' && text(node).includes('Lớp 5'))
  find(extraClass, (node) => node.type === 'input').props.onChange({ target: { checked: true } }); tree = render()
  submit(tree, 'saveSettings')
  const baseSave = calls.find((call) => call.name === 'updateStaffPayroll')
  assert.deepEqual(baseSave.args[2].salaryPolicy, { baseSalary: 6000000, includedClassCount: 4, extraRate: 90000, extraRateConfirmed: true, defaultFromStart: true, effectiveFrom: null, extraClassIds: [5] })
  const readyBase = structuredClone(baseFixture)
  Object.assign(readyBase.payroll, { extraClassIds: [5], baseMinutes: 0, extraMinutes: 90, policyConfirmed: true, policyIssues: [], canApprove: true, pay: 6135000 })
  baseSave.resolve(readyBase); await flush(); tree = render()
  assert.equal(button(tree, 'Duyệt lương tháng').props.disabled, false, 'Explicit extra class and confirmed center policy allow review')
  assert.ok(text(tree).includes('1 giờ 30 phút'))

  for (const slot of slots) slot?.cleanup?.()
  slots.length = 0; pendingEffects.length = 0; calls.length = 0
  const { default: ThuChi } = await server.ssrLoadModule('/src/components/Manager/components/ThuChi/index.jsx')
  const renderSummary = () => { cursor = 0; const result = ThuChi(); while (pendingEffects.length) pendingEffects.shift()(); return result }
  let summary = renderSummary()
  const ledgerRead = calls.find((call) => call.name === 'getLedger')
  const oldPayrollRead = calls.find((call) => call.name === 'getPayroll')
  assert.ok(ledgerRead); assert.ok(oldPayrollRead)
  ledgerRead.resolve({ month: '2026-09', items: [], categories: [], totals: { income: 10, expense: 2 } }); await flush(); summary = renderSummary()
  const monthInput = find(summary, (node) => node.type === 'input' && node.props.type === 'month')
  monthInput.props.onChange({ target: { value: '2027-01' } }); summary = renderSummary()
  const newPayrollRead = calls.filter((call) => call.name === 'getPayroll').at(-1)
  assert.deepEqual(newPayrollRead.args, ['2027-01'])
  newPayrollRead.resolve({ month: '2027-01', items: [{ ...fixture().payroll, id: 9, name: 'Giáo viên tháng mới', role: 'lecturer', rate: null, pay: null }] }); await flush(); summary = renderSummary()
  oldPayrollRead.resolve({ items: [{ ...fixture().payroll, id: 8, name: 'Kết quả cũ', role: 'lecturer' }] }); await flush(); summary = renderSummary()
  assert.ok(text(summary).includes('Giáo viên tháng mới'))
  assert.equal(text(summary).includes('Kết quả cũ'), false, 'Stale month response must not overwrite the selected month')
  assert.ok(nodes(summary).some((node) => node.props.label === 'Thu tháng 2026-09'), 'Payroll selection must not change historical ledger month')
  assert.ok(text(summary).includes('Chưa xác định'), 'Unknown rate must not be presented as a zero salary')
  assert.ok(text(summary).includes('1 nhân sự chưa có mức lương'))

  const { exportPayrollCsv, minutesText } = await server.ssrLoadModule('/src/components/Manager/components/ThuChi/payrollFormat.js')
  const originalDocument = globalThis.document, originalCreate = URL.createObjectURL, originalRevoke = URL.revokeObjectURL
  let csvBlob
  try {
    URL.createObjectURL = (blob) => { csvBlob = blob; return 'blob:test' }; URL.revokeObjectURL = () => {}
    globalThis.document = { createElement: () => ({ click() {}, remove() {} }), body: { appendChild() {} } }
    exportPayrollCsv('test.csv', [['Tên', '=HYPERLINK("bad")', '  +SUM(1,2)', 'Giáo viên', 125000]])
    const csv = await csvBlob.text()
    assert.ok(csv.includes('"\'=HYPERLINK(')); assert.ok(csv.includes('"\'  +SUM(')); assert.ok(csv.includes('"125000"'))
    assert.equal(minutesText(101), '1 giờ 41 phút', 'Approved minutes must remain exact in the UI')
  } finally { globalThis.document = originalDocument; URL.createObjectURL = originalCreate; URL.revokeObjectURL = originalRevoke }
  console.log('PASS: explicit work approval; monthly draft guards; approval/payment double-click and retry idempotency; locked payroll; confirmed 6m/4-class +90k extra policy with explicit class selection; ledger refresh; month race isolation; unknown rates; safe CSV; exact minutes.')
} finally {
  for (const slot of slots) slot?.cleanup?.()
  await server.close()
  delete globalThis.__PAYROLL_HOOKS__; delete globalThis.__PAYROLL_API__; delete globalThis.__PAYROLL_NOTIFY__
}
