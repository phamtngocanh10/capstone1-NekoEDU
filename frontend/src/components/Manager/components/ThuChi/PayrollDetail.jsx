import { useEffect, useRef, useState } from 'react'
import { CircleCheck, Download, Save, Wallet } from 'lucide-react'
import { Btn, Dialog, SelectField, TextAreaField, TextField } from '../../../../common/ui'
import { vnd } from '../../../../common/format'
import { useManager } from '../../layout/ManagerContext'
import { approveStaffPayroll, confirmStaffSession, getStaffPayroll, operationError, payStaffPayroll, updateStaffPayroll } from '../../../../api/finance'
import { ROLE_LABEL, WORK_LABEL, exportPayrollCsv, hoursText, minutesText, payrollStatus } from './payrollFormat'

const dateText = (value) => value ? String(value).slice(0, 10).split('-').reverse().join('/') : '—'
const timeText = (value) => value ? String(value).slice(0, 5) : ''
const moneyValue = (value) => value == null ? '' : String(value)
const settingValues = (payroll) => ({
  rate: moneyValue(payroll.rate), bonus: moneyValue(payroll.bonus || 0), deduction: moneyValue(payroll.deduction || 0), reason: payroll.adjustmentReason || '',
  ...(payroll.payModel === 'BASE_PLUS_EXTRA' ? { baseSalary: moneyValue(payroll.baseSalary), includedClassCount: String(payroll.includedClassCount ?? 4), extraRate: moneyValue(payroll.extraRate),
    extraRateConfirmed: Boolean(payroll.extraRateConfirmed), defaultFromStart: Boolean(payroll.defaultFromStart), effectiveFrom: payroll.effectiveFrom || '', extraClassIds: [...(payroll.extraClassIds || [])].sort((a, b) => a - b) } : {}),
})

export default function PayrollDetail({ month, staff, onClose, onChanged }) {
  const { notify } = useManager()
  const [detail, setDetail] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [settings, setSettings] = useState({ rate: '', bonus: '0', deduction: '0', reason: '' })
  const [editor, setEditor] = useState(null)
  const [substituteId, setSubstituteId] = useState('')
  const [reviewApproval, setReviewApproval] = useState(false)
  const [payment, setPayment] = useState(null)
  const requestGuard = useRef(false)
  const mounted = useRef(true)
  const paymentRequest = useRef(null)
  const loadGeneration = useRef(0)
  const contentRef = useRef(null)

  useEffect(() => {
    const dialog = contentRef.current?.closest('[role="dialog"]')
    if (!dialog) return
    const previousFocus = document.activeElement
    dialog.querySelector('button[aria-label="Đóng"]')?.focus()
    function trapFocus(event) {
      if (event.key !== 'Tab') return
      const controls = [...dialog.querySelectorAll('button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex="0"]')].filter((control) => control.offsetParent !== null)
      const first = controls[0], last = controls.at(-1)
      if (!first) { event.preventDefault(); return }
      if (event.shiftKey && (document.activeElement === first || !dialog.contains(document.activeElement))) { event.preventDefault(); last.focus() }
      if (!event.shiftKey && (document.activeElement === last || !dialog.contains(document.activeElement))) { event.preventDefault(); first.focus() }
    }
    dialog.addEventListener('keydown', trapFocus)
    return () => { dialog.removeEventListener('keydown', trapFocus); if (previousFocus?.isConnected) previousFocus.focus() }
  }, [])

  function applyDetail(data) {
    setDetail(data); setSettings(settingValues(data.payroll)); setError('')
  }
  async function load() {
    const generation = ++loadGeneration.current
    setLoading(true); setError('')
    try {
      const data = await getStaffPayroll(month, staff.id)
      if (mounted.current && generation === loadGeneration.current) applyDetail(data)
    } catch (failure) { if (mounted.current && generation === loadGeneration.current) setError(operationError(failure)) }
    finally { if (mounted.current && generation === loadGeneration.current) setLoading(false) }
  }
  useEffect(() => {
    mounted.current = true; load()
    return () => { mounted.current = false; loadGeneration.current += 1 }
  }, [month, staff.id])

  const payroll = detail?.payroll
  const locked = payroll?.locked || payroll?.status === 'APPROVED' || payroll?.status === 'PAID'
  const readOnly = locked || payroll?.legacy
  const settingsDirty = payroll && JSON.stringify(settings) !== JSON.stringify(settingValues(payroll))
  const sessionOptions = detail?.substituteSessions || []
  const basePlusExtra = payroll?.payModel === 'BASE_PLUS_EXTRA'
  const assignedClasses = detail?.assignedClasses || payroll?.assignedClasses || []
  const requiredExtraClasses = Math.max(0, assignedClasses.length - Number(settings.includedClassCount || 0))

  async function mutate(action, success, options = {}) {
    if (requestGuard.current) return
    requestGuard.current = true; setBusy(true); setError('')
    try {
      const data = await action()
      if (mounted.current) {
        applyDetail(data); setEditor(null); setSubstituteId(''); setReviewApproval(false); setPayment(null)
        notify(success)
      }
      try { await onChanged(options) } catch { notify('Đã lưu. Vui lòng tải lại sổ thu chi để xem số dư mới.') }
    } catch (failure) { if (mounted.current) setError(operationError(failure)) }
    finally { requestGuard.current = false; if (mounted.current) setBusy(false) }
  }

  function saveSettings(event) {
    event.preventDefault()
    mutate(() => updateStaffPayroll(month, staff.id, {
      rate: settings.rate === '' ? null : Number(settings.rate), bonus: Number(settings.bonus || 0), deduction: Number(settings.deduction || 0), reason: settings.reason.trim(),
      ...(basePlusExtra ? { salaryPolicy: { baseSalary: settings.baseSalary === '' ? null : Number(settings.baseSalary), includedClassCount: Number(settings.includedClassCount), extraRate: settings.extraRate === '' ? null : Number(settings.extraRate),
        extraRateConfirmed: settings.extraRateConfirmed, defaultFromStart: settings.defaultFromStart, effectiveFrom: settings.defaultFromStart ? null : settings.effectiveFrom || null, extraClassIds: settings.extraClassIds } } : {}),
    }), 'Đã lưu mức lương và điều chỉnh của tháng này')
  }

  function openSession(session, substitute = false) {
    setError(''); setReviewApproval(false); setPayment(null)
    setEditor({ session, status: substitute ? 'SUBSTITUTE' : session.workStatus || '', actualStart: timeText(session.actualStart), actualEnd: timeText(session.actualEnd), reason: session.reason || '' })
  }
  function changeWorkStatus(value) {
    const works = ['PRESENT', 'LATE', 'SUBSTITUTE'].includes(value)
    setEditor((previous) => ({ ...previous, status: value, actualStart: works ? previous.actualStart || timeText(previous.session.plannedStart) : '', actualEnd: works ? previous.actualEnd || timeText(previous.session.plannedEnd) : '' }))
  }
  function confirmSession(event) {
    event.preventDefault()
    const works = ['PRESENT', 'LATE', 'SUBSTITUTE'].includes(editor.status)
    mutate(() => confirmStaffSession(month, staff.id, editor.session.id, {
      status: editor.status, actualStart: works ? editor.actualStart : null, actualEnd: works ? editor.actualEnd : null, reason: editor.reason.trim(),
    }), 'Đã duyệt công cho buổi học')
  }
  function submitPayment(event) {
    event.preventDefault()
    const body = { date: payment.date, method: payment.method, reference: payment.reference.trim() }
    const signature = JSON.stringify(body)
    if (paymentRequest.current?.signature !== signature) paymentRequest.current = { signature, id: crypto.randomUUID() }
    mutate(() => payStaffPayroll(month, staff.id, { ...body, request_id: paymentRequest.current.id }), 'Đã ghi nhận thanh toán lương và khoản chi', { paid: true })
  }

  function exportDetail() {
    exportPayrollCsv(`Bang-cong-${month}-${staff.staffCode || staff.id}.csv`, [
      ['BẢNG CÔNG & ĐỐI SOÁT LƯƠNG', month],
      ['Nhân sự', detail.staff.name, detail.staff.staffCode, ROLE_LABEL[detail.staff.role]],
      ['Trạng thái', payrollStatus(payroll)],
      ['Giờ theo lịch', payroll.plannedHours, 'Giờ được duyệt', payroll.monthHours, 'Phút được duyệt', payroll.approvedMinutes],
      ['Cách tính', payroll.basis === 'SESSION' ? 'Theo buổi' : 'Theo giờ'],
      ...(basePlusExtra ? [['Lương cố định (VNĐ)', payroll.baseSalary, 'Số lớp trong lương cố định', payroll.includedClassCount, 'Lương/giờ lớp vượt (VNĐ)', payroll.extraRate],
        ['Ngày hiệu lực', payroll.defaultFromStart ? 'Mặc định trung tâm' : payroll.effectiveFrom, 'Chính sách đã xác nhận', payroll.policyConfirmed ? 'Có' : 'Chưa'],
        ['Phút dạy các lớp trong lương cố định', payroll.baseMinutes, 'Phút dạy các lớp vượt', payroll.extraMinutes],
        ['Lớp tính lương vượt', ...assignedClasses.filter((item) => payroll.extraClassIds?.includes(item.id)).map((item) => item.name)]] : []),
      ['Lương/giờ (VNĐ)', payroll.basis === 'SESSION' ? null : payroll.rate, 'Thưởng (VNĐ)', payroll.bonus, 'Khấu trừ (VNĐ)', payroll.deduction, 'Tổng lương (VNĐ)', payroll.pay],
      ['Lý do điều chỉnh', payroll.adjustmentReason],
      ['Ngày thanh toán', payroll.paidAt, 'Phương thức', payroll.paymentMethod === 'BANK_TRANSFER' ? 'Chuyển khoản' : payroll.paymentMethod === 'CASH' ? 'Tiền mặt' : '', 'Mã đối soát', payroll.paymentReference],
      [], ['Ngày', 'Lớp', 'Giờ bắt đầu theo lịch', 'Giờ kết thúc theo lịch', 'Số phút theo lịch', 'Trạng thái công', 'Giờ vào thực tế', 'Giờ ra thực tế', 'Số phút được duyệt', 'Lý do', 'Người duyệt', 'Duyệt lúc'],
      ...detail.sessions.map((session) => [session.date, session.className, timeText(session.plannedStart), timeText(session.plannedEnd), session.plannedMinutes,
        session.workStatus ? WORK_LABEL[session.workStatus] : session.sessionStatus === 'CANCELLED' ? 'Buổi bị hủy' : session.needsConfirmation ? 'Chưa duyệt' : 'Chưa diễn ra', timeText(session.actualStart), timeText(session.actualEnd), session.actualMinutes, session.reason, session.approverName, session.approvedAt]),
    ])
  }

  const close = () => { if (!requestGuard.current) onClose() }
  return (
    <Dialog size="xl" title={`Bảng công · ${staff.name}`} subtitle={`${ROLE_LABEL[staff.role]} · Tháng ${month}`} onClose={close}>
      <div className="payroll-detail" ref={contentRef} aria-busy={loading || busy}>
        {error && <div className="payroll-feedback payroll-feedback--error" role="alert">{error}{!detail && <Btn variant="soft" size="sm" onClick={load} disabled={loading}>Thử lại</Btn>}</div>}
        {loading ? <p className="payroll-note">Đang tải bảng công…</p> : detail && <>
          <div className="payroll-detail__top"><strong>{payrollStatus(payroll)}</strong><Btn size="sm" variant="soft" icon={Download} disabled={busy} onClick={exportDetail}>Xuất bảng công</Btn></div>
          {payroll.legacy && <p className="payroll-feedback">Bảng lương này đã được lưu theo buổi. Giữ nguyên số tiền và cách tính đã ghi nhận; cần đối soát riêng trước khi chuyển sang tính theo giờ.</p>}
          <div className="payroll-stats">
            <div><span>Giờ theo lịch</span><strong>{hoursText(payroll.plannedHours)}</strong></div>
            <div><span>{payroll.legacy ? 'Giờ đã lưu' : 'Giờ được duyệt'}</span><strong>{payroll.legacy ? hoursText(payroll.monthHours) : minutesText(payroll.approvedMinutes)}</strong></div>
            <div><span>Chờ duyệt công</span><strong>{payroll.pendingCount || 0} buổi</strong></div>
            <div><span>Tổng lương</span><strong>{payroll.pay == null ? 'Chưa xác định' : vnd(payroll.pay)}</strong></div>
          </div>

          <section className="payroll-section">
            <h3>Chi tiết từng buổi</h3>
            <div className="u-table-wrap"><table className="u-table payroll-session-table">
              <thead><tr><th>Ngày / lớp</th><th>Theo lịch</th><th>Công thực tế</th><th>Giờ được duyệt</th><th /></tr></thead>
              <tbody>{detail.sessions.map((session) => <tr key={session.id}>
                <td><strong>{dateText(session.date)}</strong><small className="payroll-cell-note">{session.className}{session.isAssigned === false ? ' · Dạy thay' : ''}</small></td>
                <td>{timeText(session.plannedStart)}–{timeText(session.plannedEnd)}<small className="payroll-cell-note">{minutesText(session.plannedMinutes)}</small></td>
                <td>{session.workStatus ? WORK_LABEL[session.workStatus] : session.sessionStatus === 'CANCELLED' ? 'Buổi bị hủy' : session.needsConfirmation ? 'Chưa duyệt' : 'Chưa diễn ra'}
                  {session.actualStart && <small className="payroll-cell-note">{timeText(session.actualStart)}–{timeText(session.actualEnd)}</small>}
                  {session.reason && <small className="payroll-cell-note">{session.reason}</small>}
                  {session.approverName && <small className="payroll-cell-note">Duyệt: {session.approverName}</small>}
                </td>
                <td>{session.approvedAt ? minutesText(session.actualMinutes) : '—'}</td>
                <td>{!readOnly && session.canConfirm && <Btn size="sm" variant="soft" disabled={busy || settingsDirty} onClick={() => openSession(session)}>{session.approvedAt ? 'Điều chỉnh' : 'Duyệt công'}</Btn>}</td>
              </tr>)}
              {!detail.sessions.length && <tr><td colSpan={5}>Chưa có buổi học được phân công trong tháng này.</td></tr>}
              </tbody>
            </table></div>
            {!readOnly && sessionOptions.length > 0 && <div className="payroll-substitute">
              <SelectField label="Bổ sung buổi dạy thay" value={substituteId} onChange={(event) => setSubstituteId(event.target.value)} disabled={busy || settingsDirty} placeholder="Chọn buổi đã dạy thay"
                options={sessionOptions.map((session) => ({ value: String(session.id), label: `${dateText(session.date)} · ${session.className} · ${timeText(session.plannedStart)}–${timeText(session.plannedEnd)}` }))} />
              <Btn size="sm" variant="soft" disabled={busy || settingsDirty || !substituteId} onClick={() => { const session = sessionOptions.find((item) => String(item.id) === substituteId); if (session) openSession(session, true) }}>Ghi nhận dạy thay</Btn>
            </div>}
            {payroll.futureCount > 0 && <p className="payroll-note">Còn {payroll.futureCount} buổi chưa diễn ra. Chỉ duyệt lương sau khi các buổi trong tháng đã kết thúc.</p>}
          </section>

          {editor && <form className="payroll-editor" onSubmit={confirmSession}>
            <h3>Duyệt công · {dateText(editor.session.date)} · {editor.session.className}</h3>
            <p className="payroll-note">Giờ theo lịch: {timeText(editor.session.plannedStart)}–{timeText(editor.session.plannedEnd)}. Kiểm tra giờ thực tế trước khi duyệt.</p>
            <div className="payroll-form-grid">
              <SelectField label="Trạng thái công" required value={editor.status} onChange={(event) => changeWorkStatus(event.target.value)} disabled={busy} placeholder="Chọn trạng thái"
                options={Object.entries(WORK_LABEL).filter(([value]) => editor.session.isAssigned !== false || value === 'SUBSTITUTE').map(([value, label]) => ({ value, label }))} />
              {['PRESENT', 'LATE', 'SUBSTITUTE'].includes(editor.status) && <>
                <TextField label="Giờ bắt đầu thực tế" type="time" required value={editor.actualStart} onChange={(event) => setEditor({ ...editor, actualStart: event.target.value })} disabled={busy} />
                <TextField label="Giờ kết thúc thực tế" type="time" required value={editor.actualEnd} onChange={(event) => setEditor({ ...editor, actualEnd: event.target.value })} disabled={busy} />
              </>}
              <TextAreaField label="Lý do / ghi chú" required={editor.status !== 'PRESENT'} value={editor.reason} onChange={(event) => setEditor({ ...editor, reason: event.target.value })} disabled={busy} maxLength={500} />
            </div>
            <div className="payroll-actions"><Btn variant="ghost" disabled={busy} onClick={() => setEditor(null)}>Hủy</Btn><Btn type="submit" icon={CircleCheck} disabled={busy || !editor.status}>{busy ? 'Đang lưu…' : 'Duyệt công buổi này'}</Btn></div>
          </form>}

          <section className="payroll-section">
            <h3>Mức lương & điều chỉnh</h3>
            {basePlusExtra && <p className="payroll-note">Lương cố định theo số lớp được giao; giờ thực dạy ở các lớp vượt được tính riêng. Kiểm tra ngày hiệu lực và mức lương lớp vượt trước khi duyệt.</p>}
            <form onSubmit={saveSettings}>
              <div className="payroll-form-grid">
                {basePlusExtra ? <>
                  <TextField label="Lương cố định / tháng (VNĐ)" type="number" min="0" step="1" value={settings.baseSalary} disabled={busy || readOnly} onChange={(event) => { setReviewApproval(false); setSettings({ ...settings, baseSalary: event.target.value }) }} />
                  <TextField label="Số lớp trong lương cố định" type="number" min="0" step="1" value={settings.includedClassCount} disabled={busy || readOnly} onChange={(event) => { setReviewApproval(false); setSettings({ ...settings, includedClassCount: event.target.value }) }} />
                  <TextField label="Lương / giờ lớp vượt (VNĐ)" type="number" min="0" step="1" value={settings.extraRate} disabled={busy || readOnly} onChange={(event) => { setReviewApproval(false); setSettings({ ...settings, extraRate: event.target.value, extraRateConfirmed: false }) }} />
                  <label className="payroll-check"><input type="checkbox" checked={settings.defaultFromStart} disabled={busy || readOnly} onChange={(event) => { setReviewApproval(false); setSettings({ ...settings, defaultFromStart: event.target.checked, effectiveFrom: event.target.checked ? '' : settings.effectiveFrom }) }} />Mặc định trung tâm từ khi bắt đầu hoạt động.</label>
                  {!settings.defaultFromStart && <TextField label="Ngày bắt đầu áp dụng" type="date" max={`${month}-01`} value={settings.effectiveFrom} disabled={busy || readOnly} onChange={(event) => { setReviewApproval(false); setSettings({ ...settings, effectiveFrom: event.target.value }) }} hint="Áp dụng khi có thay đổi chính sách được xác nhận." />}
                  <label className="payroll-check"><input type="checkbox" checked={settings.extraRateConfirmed} disabled={busy || readOnly} onChange={(event) => { setReviewApproval(false); setSettings({ ...settings, extraRateConfirmed: event.target.checked }) }} />Trung tâm đã xác nhận mức lương theo giờ cho lớp vượt.</label>
                </> : <TextField label={payroll.basis === 'SESSION' ? 'Lương / giờ' : 'Lương / giờ (VNĐ)'} type="number" min="0" step="1" value={payroll.basis === 'SESSION' ? '' : settings.rate} placeholder={payroll.basis === 'SESSION' ? 'Bảng lương theo buổi' : 'Chưa cấu hình'} disabled={busy || readOnly}
                  onChange={(event) => { setReviewApproval(false); setSettings({ ...settings, rate: event.target.value }) }} hint={!readOnly ? `Áp dụng riêng tháng ${month}.` : undefined} />
                }
                <TextField label="Thưởng (VNĐ)" type="number" min="0" step="1" value={settings.bonus} disabled={busy || readOnly} onChange={(event) => { setReviewApproval(false); setSettings({ ...settings, bonus: event.target.value }) }} />
                <TextField label="Khấu trừ (VNĐ)" type="number" min="0" step="1" value={settings.deduction} disabled={busy || readOnly} onChange={(event) => { setReviewApproval(false); setSettings({ ...settings, deduction: event.target.value }) }} />
                <TextAreaField label="Lý do điều chỉnh" value={settings.reason} required={Number(settings.bonus) > 0 || Number(settings.deduction) > 0} disabled={busy || readOnly} maxLength={500} onChange={(event) => { setReviewApproval(false); setSettings({ ...settings, reason: event.target.value }) }} />
              </div>
              {basePlusExtra && <div className="payroll-class-policy">
                <h4>Lớp tính lương vượt</h4>
                <p className="payroll-note">Có {assignedClasses.length} lớp trong tháng. Chọn đúng {requiredExtraClasses} lớp vượt; các lớp còn lại nằm trong lương cố định.</p>
                <div className="payroll-class-choices">{assignedClasses.map((item) => <label className="payroll-check" key={item.id}>
                  <input type="checkbox" checked={settings.extraClassIds.includes(item.id)} disabled={busy || readOnly} onChange={(event) => {
                    setReviewApproval(false); setSettings({ ...settings, extraClassIds: (event.target.checked ? [...settings.extraClassIds, item.id] : settings.extraClassIds.filter((id) => id !== item.id)).sort((a, b) => a - b) })
                  }} />
                  <span><strong>{item.name}</strong><small className="payroll-cell-note">Công được duyệt: {minutesText(item.approvedMinutes)}</small></span>
                </label>)}</div>
                <p className="payroll-note">Đã chọn {settings.extraClassIds.length}/{requiredExtraClasses} lớp vượt.</p>
              </div>}
              {!readOnly && <div className="payroll-actions"><Btn icon={Save} type="submit" variant="soft" disabled={busy || !settingsDirty}>{busy ? 'Đang lưu…' : 'Lưu mức lương & điều chỉnh'}</Btn></div>}
            </form>
            {settingsDirty && <p className="payroll-note">Có thay đổi chưa lưu. Lưu mức lương và điều chỉnh trước khi tiếp tục đối soát.</p>}
            {basePlusExtra && (payroll.policyIssues || []).map((issue, index) => <p key={index} className="payroll-feedback">{issue}</p>)}
            {basePlusExtra && <p className="payroll-note">Công được duyệt trong lương cố định: {minutesText(payroll.baseMinutes)} · Công được duyệt của lớp vượt: {minutesText(payroll.extraMinutes)}.</p>}
            <div className="tc-total"><span>Tổng lương tháng {month}</span><b>{payroll.pay == null ? 'Chưa xác định' : vnd(payroll.pay)}</b></div>
            {!readOnly && !payroll.canApprove && <p className="payroll-note">{!basePlusExtra && payroll.rate == null ? 'Chưa có mức lương theo giờ. ' : ''}{payroll.pendingCount > 0 ? 'Cần duyệt đủ các buổi đã kết thúc. ' : ''}{!payroll.monthHours && !payroll.pendingCount && !payroll.futureCount ? 'Cần ghi nhận công thực tế trước khi duyệt lương.' : ''}</p>}
            {payroll.status === 'PAID' && <p className="payroll-note">Đã thanh toán {vnd(payroll.pay)} · {dateText(payroll.paidAt)} · {payroll.paymentMethod === 'BANK_TRANSFER' ? 'Chuyển khoản' : 'Tiền mặt'}{payroll.paymentReference ? ` · ${payroll.paymentReference}` : ''}</p>}
          </section>

          {reviewApproval && <section className="payroll-editor">
            <h3>Xác nhận duyệt lương</h3>
            <p>Tháng {month} · {staff.name} · {minutesText(payroll.approvedMinutes)} · <strong>{vnd(payroll.pay)}</strong></p>
            <p className="payroll-note">Sau khi duyệt, bảng công và số tiền tháng này được khóa để đối soát thanh toán.</p>
            <div className="payroll-actions"><Btn variant="ghost" disabled={busy} onClick={() => setReviewApproval(false)}>Quay lại</Btn><Btn disabled={busy} icon={CircleCheck} onClick={() => mutate(() => approveStaffPayroll(month, staff.id), 'Đã duyệt lương tháng')}>{busy ? 'Đang duyệt…' : 'Xác nhận duyệt lương'}</Btn></div>
          </section>}

          {payment && <form className="payroll-editor" onSubmit={submitPayment}>
            <h3>Ghi nhận thanh toán lương</h3>
            <p>Số tiền thanh toán: <strong>{vnd(payroll.pay)}</strong></p>
            <div className="payroll-form-grid">
              <TextField label="Ngày thanh toán thực tế" type="date" required max={detail.today} value={payment.date} disabled={busy} onChange={(event) => setPayment({ ...payment, date: event.target.value })} />
              <SelectField label="Phương thức" value={payment.method} disabled={busy} onChange={(event) => setPayment({ ...payment, method: event.target.value })} options={[{ value: 'BANK_TRANSFER', label: 'Chuyển khoản' }, { value: 'CASH', label: 'Tiền mặt' }]} />
              <TextField label="Mã giao dịch / số phiếu chi" full value={payment.reference} required={payment.method === 'BANK_TRANSFER'} disabled={busy} maxLength={200} onChange={(event) => setPayment({ ...payment, reference: event.target.value })} />
            </div>
            <label className="payroll-check"><input type="checkbox" required checked={payment.confirmed} disabled={busy} onChange={(event) => setPayment({ ...payment, confirmed: event.target.checked })} />Tôi xác nhận khoản lương này đã được thanh toán cho nhân sự.</label>
            <div className="payroll-actions"><Btn variant="ghost" disabled={busy} onClick={() => setPayment(null)}>Quay lại</Btn><Btn type="submit" icon={Wallet} disabled={busy || !payment.confirmed}>{busy ? 'Đang ghi nhận…' : 'Xác nhận đã thanh toán'}</Btn></div>
          </form>}
        </>}
      </div>
      <div className="u-modal__foot payroll-detail__foot">
        <Btn variant="ghost" disabled={busy} onClick={close}>Đóng</Btn>
        {detail && !loading && !readOnly && !reviewApproval && <Btn icon={CircleCheck} disabled={busy || settingsDirty || !!editor || !payroll.canApprove} onClick={() => { setPayment(null); setReviewApproval(true) }}>Duyệt lương tháng</Btn>}
        {detail && !loading && payroll.canPay && !payment && <Btn icon={Wallet} disabled={busy} onClick={() => { setReviewApproval(false); setPayment({ date: detail.today, method: 'BANK_TRANSFER', reference: '', confirmed: false }) }}>Ghi nhận thanh toán</Btn>}
      </div>
    </Dialog>
  )
}
