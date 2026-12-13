import { Fragment, useEffect, useRef, useState } from 'react'
import { CalendarCheck, Plus, Save } from 'lucide-react'
import { Btn, Card, CardHead, Dialog, SelectField, TextField } from '../../../../common/ui'
import { useManager } from '../../layout/ManagerContext'
import { operationError } from '../../../../api/finance'
import { activateForeignTeachingPlan, createForeignTeachingPlan, getForeignTeaching, updateForeignTeachingRule } from '../../../../api/foreignTeaching'
import './foreignAssignments.css'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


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
  const { t: uiT } = useUiLanguage()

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
    <CardHead title={uiT("Phân công giáo viên nước ngoài")} sub={uiT("Mỗi lớp được phân công 30 phút mỗi tuần.")}>
      <Btn size="sm" variant="soft" icon={Plus} disabled={busy || loading || !catalog} onClick={() => { setShowCreate((value) => !value); setEditor(null); setConfirmed(false) }}>{uiT("Lập phương án")}</Btn>
    </CardHead>
    {error && <div className="foreign-feedback foreign-feedback--error" role="alert">{uiT(error)}{!catalog && <Btn size="sm" variant="soft" disabled={loading} onClick={load}>{uiT("Thử lại")}</Btn>}</div>}
    {loading ? <p className="foreign-note">{uiT("Đang tải phân công…")}</p> : catalog && <>
      {showCreate && <form className="foreign-editor" onSubmit={(event) => {
        event.preventDefault(); mutate(() => createForeignTeachingPlan({ effectiveFrom: createDate }), 'Đã lập phương án để kiểm tra trước khi áp dụng', { chooseNew: true })
      }}>
        <TextField label={uiT("Ngày dự kiến bắt đầu")} type="date" required min={catalog.today} value={createDate} disabled={busy} onChange={(event) => setCreateDate(event.target.value)} />
        <div className="foreign-actions"><Btn variant="ghost" disabled={busy} onClick={() => setShowCreate(false)}>{uiT("Hủy")}</Btn><Btn type="submit" icon={Plus} disabled={busy}>{busy ? uiT("Đang lập…") : uiT("Tạo phương án dự thảo")}</Btn></div>
      </form>}
      {(catalog.plans || []).length > 1 && <div className="foreign-plan-select"><SelectField label={uiT("Phương án")} disabled={busy} value={selectedId} options={catalog.plans.map((item) => ({ value: String(item.id), label: `Phương án ${item.id} · Từ ${dateLabel(item.effectiveFrom)} · ${item.status === 'DRAFT' ? 'Dự thảo' : item.status === 'ACTIVE' ? 'Đang áp dụng' : 'Đã lưu'}` }))} onChange={(event) => {
        const selected = catalog.plans.find((item) => String(item.id) === event.target.value)
        setSelectedId(event.target.value); setActivationDate(clampDate(selected?.effectiveFrom, catalog.today)); setConfirmed(false); setEditor(null)
      }} /></div>}
      {plan ? <>
        <div className="foreign-status"><strong>{draft ? uiT("Dự thảo · Chờ kiểm tra và xác nhận") : plan.status === 'ACTIVE' ? uiT("Đang áp dụng") : uiT("Đã lưu")}</strong><span>{draft ? uiT("Dự kiến từ") : uiT("Áp dụng từ")} {dateLabel(plan.effectiveFrom)}</span></div>
        {(plan.missingClasses || []).length > 0 && <div className="foreign-feedback" role="status">{uiT("Chưa phân công:")}{' '}{plan.missingClasses.map((item) => item.name).join(', ')}</div>}
        <div className="foreign-loads">{(plan.teacherLoads || []).map((teacher) => <div key={teacher.staffId}><strong>{teacher.name}</strong><span>{teacher.classCount}{' '}{uiT("lớp ·")}{' '}{uiT(durationText(teacher.weeklyMinutes))}{uiT("/tuần")}</span>{teacher.upcomingClassCount > 0 && <span>+{teacher.upcomingClassCount}{' '}{uiT("lớp sắp khai giảng")}</span>}</div>)}</div>
        <div className="u-table-wrap"><table className="u-table foreign-table"><thead><tr><th>{uiT("Lớp")}</th><th>{uiT("Giáo viên")}</th><th>{uiT("Ngày cố định")}</th><th>{uiT("Khung giờ")}</th><th /></tr></thead><tbody>
          {(() => {
            const groups = [
              ['current', 'Lớp trong kỳ phân công'],
              ['upcoming', 'Lớp sắp khai giảng'],
              ['ended', 'Lớp đã kết thúc'],
            ].map(([timing, label]) => ({ timing, label, assignments: (plan.assignments || []).filter((rule) => rule.timing === timing) }))
              .filter((group) => group.assignments.length > 0)
            const showGroupHeader = groups.length > 1 || (groups[0] && groups[0].timing !== 'current')
            return groups.map(({ timing, label, assignments }) => <Fragment key={timing}>
              {showGroupHeader && <tr><th colSpan={5}>{uiT(label)}</th></tr>}
              {assignments.map((rule) => <tr key={rule.id}><td><strong>{rule.className}</strong><small style={{ display: 'block' }}>{dateLabel(rule.teachingFrom)} – {dateLabel(rule.teachingUntil)}</small></td><td>{rule.teacherName}</td><td>{uiT(dayLabel(rule.dayOfWeek))}</td><td>{clock(rule.startTime)}–{clock(rule.endTime)}</td><td>{draft && timing !== 'ended' && <Btn size="sm" variant="soft" disabled={busy} onClick={() => { setError(''); setConfirmed(false); setShowCreate(false); setEditor({ ...rule, staffId: String(rule.staffId), scheduleId: String(rule.scheduleId), startTime: clock(rule.startTime) }) }}>{uiT("Điều chỉnh")}</Btn>}</td></tr>)}
            </Fragment>)
          })()}
        </tbody></table></div>
        {(plan.upcomingClasses || []).length > 0 && <div className="foreign-feedback"><div><strong>{uiT("Lớp sắp khai giảng chưa phân công")}</strong><ul>{plan.upcomingClasses.map((item) => <li key={item.id}>{item.name}{' '}{uiT("· Khai giảng")}{' '}{dateLabel(item.startDate)}</li>)}</ul></div></div>}
        {editor && draft && <Dialog title={uiT("Điều chỉnh · {0}", undefined, { "0": editor.className })} subtitle={uiT("Chọn giáo viên và khung giờ dạy 30 phút cho lớp.")} onClose={() => { if (!busy) { setEditor(null); setError('') } }}>
        {error && <div className="foreign-feedback foreign-feedback--error" role="alert">{uiT(error)}</div>}
        <form className="foreign-editor" onSubmit={(event) => {
          event.preventDefault(); mutate(() => updateForeignTeachingRule(plan.id, editor.id, { staffId: Number(editor.staffId), scheduleId: Number(editor.scheduleId), startTime: editor.startTime }), 'Đã điều chỉnh phương án phân công')
        }}>
          <div className="foreign-form-grid">
            <SelectField label={uiT("Giáo viên")} required disabled={busy} value={editor.staffId} onChange={(event) => setEditor({ ...editor, staffId: event.target.value })} options={(catalog.teachers || []).map((teacher) => ({ value: String(teacher.id), label: teacher.name, translate: false }))} />
            <SelectField label={uiT("Buổi học trong tuần")} required disabled={busy} value={editor.scheduleId} onChange={(event) => { const schedule = schedules.find((item) => String(item.id) === event.target.value); setEditor({ ...editor, scheduleId: event.target.value, startTime: clock(schedule?.startTime) }) }} options={schedules.map((schedule) => ({ value: String(schedule.id), label: `${dayLabel(schedule.dayOfWeek)} · ${clock(schedule.startTime)}–${clock(schedule.endTime)}` }))} />
            <TextField label={uiT("Giờ bắt đầu (30 phút)")} type="time" required disabled={busy} min={editedSchedule ? clock(editedSchedule.startTime) : undefined} max={editedSchedule ? lastStart(editedSchedule.endTime) : undefined} value={editor.startTime} onChange={(event) => setEditor({ ...editor, startTime: event.target.value })} />
          </div>
          <div className="foreign-actions"><Btn variant="ghost" disabled={busy} onClick={() => { setEditor(null); setError('') }}>{uiT("Hủy")}</Btn><Btn type="submit" icon={Save} disabled={busy}>{busy ? uiT("Đang lưu…") : uiT("Lưu điều chỉnh")}</Btn></div>
        </form></Dialog>}
        {draft && !editor && !showCreate && <form className="foreign-activation" onSubmit={(event) => {
          event.preventDefault(); if (confirmed) mutate(() => activateForeignTeachingPlan(plan.id, { effectiveFrom: activationDate }), 'Đã áp dụng lịch giáo viên nước ngoài')
        }}>
          <TextField label={uiT("Ngày chính thức bắt đầu")} type="date" required min={catalog.today} value={activationDate} disabled={busy} onChange={(event) => { setActivationDate(event.target.value); setConfirmed(false) }} />
          <label className="foreign-confirm"><input type="checkbox" required disabled={busy} checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} />{uiT("Tôi đã kiểm tra giáo viên, lớp và khung giờ trong phương án này.")}</label>
          <div className="foreign-actions"><Btn type="submit" icon={CalendarCheck} disabled={busy || !confirmed || !activationDate}>{busy ? uiT("Đang áp dụng…") : uiT("Xác nhận áp dụng lịch định kỳ")}</Btn></div>
        </form>}
      </> : <p className="foreign-note">{uiT("Chưa có phương án phân công. Chọn “Lập phương án” để sắp lịch cho các lớp.")}</p>}
    </>}
  </Card>
}
