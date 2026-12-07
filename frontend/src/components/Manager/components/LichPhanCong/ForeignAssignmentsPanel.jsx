import { useEffect, useRef, useState } from 'react'
import { CalendarCheck, Plus, Save } from 'lucide-react'
import { Btn, Card, CardHead, SelectField, TextField } from '../../../../common/ui'
import { useManager } from '../../layout/ManagerContext'
import { operationError } from '../../../../api/finance'
import { activateForeignTeachingPlan, createForeignTeachingPlan, getForeignTeaching, updateForeignTeachingRule } from '../../../../api/foreignTeaching'
import './foreignAssignments.css'

const dayLabel = (day) => Number(day) === 7 ? 'Chủ nhật' : `Thứ ${Number(day) + 1}`
const clock = (value) => String(value || '').slice(0, 5)
const durationText = (value) => { const minutes = Number(value || 0); return `${Math.floor(minutes / 60)} giờ${minutes % 60 ? ` ${minutes % 60} phút` : ''}` }
const latestPlan = (plans = []) => plans.find((plan) => plan.status === 'DRAFT') || plans.find((plan) => plan.status === 'ACTIVE') || plans[0]
const dateLabel = (value) => value ? String(value).slice(0, 10).split('-').reverse().join('/') : 'Chưa xác nhận'
const clampDate = (value, minDate) => (!value ? (minDate || '') : (minDate && value < minDate ? minDate : value))
function lastStart(value) {
  const [hours, minutes] = clock(value).split(':').map(Number)
  const total = hours * 60 + minutes - 30
  return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}

export default function ForeignAssignmentsPanel() {
  const { notify } = useManager()
  const [catalog, setCatalog] = useState(null)
  const [selectedId, setSelectedId] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [createDate, setCreateDate] = useState('')
  const [showCreate, setShowCreate] = useState(false)
  const [activationDate, setActivationDate] = useState('')
  const [confirmed, setConfirmed] = useState(false)
  const [editor, setEditor] = useState(null)
  const requestGuard = useRef(false)
  const generation = useRef(0)
  const mounted = useRef(true)

  function applyCatalog(data, preferredId) {
    setCatalog(data)
    const selected = data.plans?.find((plan) => String(plan.id) === String(preferredId)) || latestPlan(data.plans)
    setSelectedId(String(selected?.id || '')); setActivationDate(clampDate(selected?.effectiveFrom, data.today))
    setCreateDate(data.today || ''); setConfirmed(false); setEditor(null); setError('')
  }
  async function load() {
    const request = ++generation.current
    setLoading(true); setError('')
    try { const data = await getForeignTeaching(); if (mounted.current && request === generation.current) applyCatalog(data) }
    catch (failure) { if (mounted.current && request === generation.current) setError(operationError(failure)) }
    finally { if (mounted.current && request === generation.current) setLoading(false) }
  }
  useEffect(() => { mounted.current = true; load(); return () => { mounted.current = false; generation.current += 1 } }, [])
  const plan = catalog?.plans?.find((item) => String(item.id) === selectedId)
  const draft = plan?.status === 'DRAFT'
  const schedules = (catalog?.classSchedules || []).filter((schedule) => schedule.classId === editor?.classId)
  const editedSchedule = schedules.find((schedule) => String(schedule.id) === String(editor?.scheduleId))

  async function mutate(action, success, { chooseNew = false } = {}) {
    if (requestGuard.current) return
    requestGuard.current = true; setBusy(true); setError('')
    try {
      const oldIds = new Set((catalog?.plans || []).map((item) => item.id))
      await action()
      const data = await getForeignTeaching()
      if (mounted.current) {
        const preferred = chooseNew ? data.plans?.find((item) => !oldIds.has(item.id))?.id : plan?.id
        applyCatalog(data, preferred); setShowCreate(false); notify(success)
      }
    } catch (failure) { if (mounted.current) setError(operationError(failure)) }
    finally { requestGuard.current = false; if (mounted.current) setBusy(false) }
  }

  return <Card>
    <CardHead title="Phân công giáo viên nước ngoài" sub="Mỗi lớp 30 phút mỗi tuần, giữ cố định cho đến khi có thay đổi.">
      <Btn size="sm" variant="soft" icon={Plus} disabled={busy || loading || !catalog} onClick={() => { setShowCreate((value) => !value); setEditor(null); setConfirmed(false) }}>Lập phương án</Btn>
    </CardHead>
    {error && <div className="foreign-feedback foreign-feedback--error" role="alert">{error}{!catalog && <Btn size="sm" variant="soft" disabled={loading} onClick={load}>Thử lại</Btn>}</div>}
    {loading ? <p className="foreign-note">Đang tải phân công…</p> : catalog && <>
      {showCreate && <form className="foreign-editor" onSubmit={(event) => {
        event.preventDefault(); mutate(() => createForeignTeachingPlan({ effectiveFrom: createDate }), 'Đã lập phương án để kiểm tra trước khi áp dụng', { chooseNew: true })
      }}>
        <TextField label="Ngày dự kiến bắt đầu" type="date" required min={catalog.today} value={createDate} disabled={busy} onChange={(event) => setCreateDate(event.target.value)} />
        <p className="foreign-note">Phương án được phân bổ đều theo lịch của các lớp. Kiểm tra và điều chỉnh trước khi áp dụng.</p>
        <div className="foreign-actions"><Btn variant="ghost" disabled={busy} onClick={() => setShowCreate(false)}>Hủy</Btn><Btn type="submit" icon={Plus} disabled={busy}>{busy ? 'Đang lập…' : 'Tạo phương án dự thảo'}</Btn></div>
      </form>}
      {(catalog.plans || []).length > 1 && <div className="foreign-plan-select"><SelectField label="Phương án" disabled={busy} value={selectedId} options={catalog.plans.map((item) => ({ value: String(item.id), label: `${item.code} · ${item.status === 'DRAFT' ? 'Dự thảo' : item.status === 'ACTIVE' ? 'Đang áp dụng' : 'Đã lưu'}` }))} onChange={(event) => {
        const selected = catalog.plans.find((item) => String(item.id) === event.target.value)
        setSelectedId(event.target.value); setActivationDate(clampDate(selected?.effectiveFrom, catalog.today)); setConfirmed(false); setEditor(null)
      }} /></div>}
      {plan ? <>
        <div className="foreign-status"><strong>{draft ? 'Dự thảo · Chờ kiểm tra và xác nhận' : plan.status === 'ACTIVE' ? 'Đang áp dụng' : 'Đã lưu'}</strong><span>{draft ? 'Dự kiến từ' : 'Áp dụng từ'} {dateLabel(plan.effectiveFrom)}</span></div>
        <div className="foreign-loads">{(plan.teacherLoads || []).map((teacher) => <div key={teacher.staffId}><strong>{teacher.name}</strong><span>{teacher.classCount} lớp · {durationText(teacher.weeklyMinutes)}/tuần</span></div>)}</div>
        <div className="u-table-wrap"><table className="u-table foreign-table"><thead><tr><th>Lớp</th><th>Giáo viên</th><th>Ngày cố định</th><th>Khung giờ</th><th /></tr></thead><tbody>
          {(plan.assignments || []).map((rule) => <tr key={rule.id}><td><strong>{rule.className}</strong></td><td>{rule.teacherName}</td><td>{dayLabel(rule.dayOfWeek)}</td><td>{clock(rule.startTime)}–{clock(rule.endTime)}</td><td>{draft && <Btn size="sm" variant="soft" disabled={busy} onClick={() => { setConfirmed(false); setShowCreate(false); setEditor({ ...rule, staffId: String(rule.staffId), scheduleId: String(rule.scheduleId), startTime: clock(rule.startTime) }) }}>Điều chỉnh</Btn>}</td></tr>)}
        </tbody></table></div>
        {editor && draft && <form className="foreign-editor" onSubmit={(event) => {
          event.preventDefault(); mutate(() => updateForeignTeachingRule(plan.id, editor.id, { staffId: Number(editor.staffId), scheduleId: Number(editor.scheduleId), startTime: editor.startTime }), 'Đã điều chỉnh phương án phân công')
        }}>
          <h4>Điều chỉnh · {editor.className}</h4>
          <div className="foreign-form-grid">
            <SelectField label="Giáo viên" required disabled={busy} value={editor.staffId} onChange={(event) => setEditor({ ...editor, staffId: event.target.value })} options={(catalog.teachers || []).map((teacher) => ({ value: String(teacher.id), label: teacher.name }))} />
            <SelectField label="Buổi học trong tuần" required disabled={busy} value={editor.scheduleId} onChange={(event) => { const schedule = schedules.find((item) => String(item.id) === event.target.value); setEditor({ ...editor, scheduleId: event.target.value, startTime: clock(schedule?.startTime) }) }} options={schedules.map((schedule) => ({ value: String(schedule.id), label: `${dayLabel(schedule.dayOfWeek)} · ${clock(schedule.startTime)}–${clock(schedule.endTime)}` }))} />
            <TextField label="Giờ bắt đầu (30 phút)" type="time" required disabled={busy} min={editedSchedule ? clock(editedSchedule.startTime) : undefined} max={editedSchedule ? lastStart(editedSchedule.endTime) : undefined} value={editor.startTime} onChange={(event) => setEditor({ ...editor, startTime: event.target.value })} />
          </div>
          <div className="foreign-actions"><Btn variant="ghost" disabled={busy} onClick={() => setEditor(null)}>Hủy</Btn><Btn type="submit" icon={Save} disabled={busy}>{busy ? 'Đang lưu…' : 'Lưu điều chỉnh'}</Btn></div>
        </form>}
        {draft && !editor && !showCreate && <form className="foreign-activation" onSubmit={(event) => {
          event.preventDefault(); if (confirmed) mutate(() => activateForeignTeachingPlan(plan.id, { effectiveFrom: activationDate }), 'Đã áp dụng lịch giáo viên nước ngoài')
        }}>
          <TextField label="Ngày chính thức bắt đầu" type="date" required min={catalog.today} value={activationDate} disabled={busy} onChange={(event) => { setActivationDate(event.target.value); setConfirmed(false) }} />
          <label className="foreign-confirm"><input type="checkbox" required disabled={busy} checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} />Tôi đã kiểm tra giáo viên, lớp và khung giờ trong phương án này.</label>
          <div className="foreign-actions"><Btn type="submit" icon={CalendarCheck} disabled={busy || !confirmed || !activationDate}>{busy ? 'Đang áp dụng…' : 'Xác nhận áp dụng lịch định kỳ'}</Btn></div>
        </form>}
      </> : <p className="foreign-note">Chưa có phương án phân công. Chọn “Lập phương án” để sắp lịch cho các lớp.</p>}
    </>}
  </Card>
}
