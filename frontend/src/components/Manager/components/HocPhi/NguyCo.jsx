import { useEffect, useRef, useState } from 'react'
import { Sliders, Sparkles, TriangleAlert } from 'lucide-react'
import { BackLink, Btn, Card, CheckRow, Chip, DataTable, Dialog, Notice, Pager, Progress, SelectField, TextField } from '../../../../common/ui'
import { ActionInsightBox, RecheckNoteDialog, TechDetailsButton, cleanBusinessText, formatFriendlyParameterChange, riskLevelInfo } from '../../../../common/aiCopy'
import { vnd } from '../../../../common/format'
import { usePageHeader, useManager } from '../../layout/ManagerContext'
import { getTuitionRisks, remindTuitionRisk, operationError } from '../../../../api/finance'
import { simulateTuitionWhatIf } from '../../../../api/ai'
import { reviewProposal } from '../../../../api/admissions'
import { getRecipientAccounts } from '../../../../api/recipientAccounts'
import RecipientAccountsPanel from '../../../../common/RecipientAccountsPanel'
import { recipientStatusLabel, tuitionRecipient, tuitionReminderFeedback } from './tuitionReminderState'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


const PAGE_SIZE = 20

function riskTone(level, pct) {
  if (level === 'HIGH' || pct >= 70) return 'var(--danger)'
  if (level === 'MEDIUM' || pct >= 35) return 'var(--warning-fill)'
  return 'var(--success-fill)'
}

// Học viên nguy cơ chậm học phí — Phân tích Học phí & Công nợ
export default function NguyCo() {
  const { t: uiT } = useUiLanguage()

  const { notify } = useManager()
  usePageHeader(uiT("Phân tích Học phí & Công nợ"), uiT("Theo dõi nguy cơ trễ hạn, nguyên nhân chính và gợi ý phương án hỗ trợ phụ huynh"))
  const [RISKS, setRisks] = useState([])
  const [aiMeta, setAiMeta] = useState({ available: true, model: '' })
  const [coverage, setCoverage] = useState(null)
  const [selectedIds, setSelectedIds] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [sending, setSending] = useState(null)
  const [whatIfTarget, setWhatIfTarget] = useState(null)
  const [simForm, setSimForm] = useState(null)
  const [simResult, setSimResult] = useState(null)
  const [simLoading, setSimLoading] = useState(false)
  const [recheckTarget, setRecheckTarget] = useState(null)
  const [page, setPage] = useState(1)
  const busy = useRef(false)

  async function refresh() {
    setLoading(true); setError('')
    try {
      const [data, recipients] = await Promise.all([getTuitionRisks(), getRecipientAccounts()])
      setRisks(data.items || [])
      setAiMeta({ available: data.aiAvailable !== false, model: data.aiModel || 'Mô hình phân tích học phí', reason: data.aiFallbackReason })
      setCoverage(recipients)
    } catch (failure) { setError(operationError(failure)); throw failure }
    finally { setLoading(false) }
  }
  useEffect(() => { refresh().catch((err) => notify(operationError(err))) }, [])

  const total = RISKS.reduce((sum, student) => sum + student.debt, 0)
  const highRiskList = RISKS.filter((r) => r.riskLevel === 'HIGH' || (r.overdueProbabilityPct ?? 0) >= 70)
  const highRiskDebt = highRiskList.reduce((sum, r) => sum + r.debt, 0)

  async function remindStudent(student) {
    if (busy.current) return
    busy.current = true; setSending(student.id)
    try {
      const fresh = await getRecipientAccounts()
      setCoverage(fresh)
      const recipient = tuitionRecipient(fresh, student.studentId)
      if (recipient?.status !== 'READY' || !recipient.recipientCount) {
        setSelectedIds([student.studentId])
        notify(`${student.name}: ${recipientStatusLabel(recipient?.status)}. Kiểm tra mục tài khoản người nhận trước khi gửi.`)
        return
      }
      const result = await remindTuitionRisk(student.id)
      notify(tuitionReminderFeedback(result, student.name))
      await refresh()
    } catch (failure) {
      setSelectedIds([student.studentId])
      const rejected = failure.response?.data?.errors?.recipientCoverage
      if (rejected?.students) setCoverage((current) => ({ ...current, students: [
        ...(current?.students ?? []).filter((item) => !rejected.students.some((row) => row.studentId === item.studentId)), ...rejected.students,
      ] }))
      notify(operationError(failure))
    } finally { busy.current = false; setSending(null) }
  }

  async function submitRecheck(note) {
    if (!recheckTarget) return
    const student = recheckTarget
    setSending(student.id)
    try {
      await reviewProposal(student.id, 'recheck', note)
      notify(`Đã chuyển hồ sơ ${student.name} sang trạng thái Yêu cầu kiểm tra lại.`)
      setRecheckTarget(null)
      await refresh()
    } catch (failure) {
      notify(operationError(failure))
    } finally {
      setSending(null)
    }
  }

  function openWhatIf(row) {
    const base = row.liveFeatures || {
      student_id: row.code,
      has_sibling: false,
      absent_sessions_prev: 0,
      days_since_enrollment: 90,
      enrollment_month: 9,
      level_group: 'Kid',
      prev_cycle_status_1: 'PAID',
      prev_cycle_status_2: 'OVERDUE',
      has_deduction: false,
    }
    setWhatIfTarget(row)
    setSimForm(base)
    setSimResult({
      available: aiMeta.available,
      overdueProbabilityPct: row.overdueProbabilityPct ?? 100,
      riskLevel: row.riskLevel || 'HIGH',
      shapReasons: row.shapReasons || [],
      interventions: row.interventions || [],
    })
  }

  async function runWhatIfSimulation() {
    if (!simForm || simLoading) return
    setSimLoading(true)
    try {
      const res = await simulateTuitionWhatIf(simForm)
      setSimResult(res)
    } catch (failure) {
      notify(operationError(failure))
    } finally {
      setSimLoading(false)
    }
  }

  const toggleStudent = (id, checked) => setSelectedIds((current) => checked ? [...new Set([...current, id])] : current.filter((value) => value !== id))

  const readyTotalCount = RISKS.filter((r) => tuitionRecipient(coverage, r.studentId)?.status === 'READY').length
  const needPhoneCount = Math.max(0, RISKS.length - readyTotalCount)

  const columns = [
    { key: 'selected', label: 'Chọn', width: '5%', render: (r) => <input type="checkbox" aria-label={uiT("Chọn tài khoản nhận cho {0}", undefined, { "0": r.name })} checked={selectedIds.includes(r.studentId)} onChange={(event) => toggleStudent(r.studentId, event.target.checked)} /> },
    {
      key: 'name', label: 'Học viên', width: '17%',
      render: (r) => (
        <div>
          <strong>{r.name}</strong>
          <small className="u-faint" style={{ display: 'block' }}>{r.code} · {r.className}</small>
        </div>
      ),
    },
    { key: 'debt', label: 'Còn nợ', width: '12%', render: (r) => <strong className="u-bad">{uiT(vnd(r.debt))}</strong> },
    {
      key: 'prob', label: 'Khả năng trễ hạn', width: '17%',
      render: (r) => {
        const pct = r.overdueProbabilityPct ?? 100
        const lvl = r.riskLevel || 'HIGH'
        const info = riskLevelInfo(lvl)
        return (
          <div style={{ display: 'grid', gap: 4 }}>
            <div className="u-row" style={{ justifyContent: 'space-between' }}>
              <strong style={{ color: riskTone(lvl, pct) }}>{pct}%</strong>
              <Chip tone={info.tone}>{uiT(info.label)}</Chip>
            </div>
            <Progress value={pct} color={riskTone(lvl, pct)} label={uiT("Khả năng trễ hạn")} />
          </div>
        )
      },
    },
    {
      key: 'reason', label: 'Nguyên nhân & dấu hiệu chính', width: '28%',
      render: (r) => (
        <div style={{ display: 'grid', gap: 4 }}>
          <span>{uiT(cleanBusinessText(r.reason))}</span>
          {Array.isArray(r.shapReasons) && r.shapReasons.length > 0 && (
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
              {r.shapReasons.slice(0, 3).map((tag, idx) => (
                <span key={`${r.id}-factor-${idx}`} style={{ fontSize: 11, background: '#f1f5f9', color: '#334155', borderRadius: 6, padding: '2px 7px' }}>
                  {uiT(cleanBusinessText(tag))}
                </span>
              ))}
            </div>
          )}
        </div>
      ),
    },
    {
      key: 'act', label: 'Thao tác & Phê duyệt', width: '22%',
      render: (r) => (
        <div style={{ display: 'grid', gap: 6 }}>
          <div className="u-row" style={{ gap: 6, flexWrap: 'wrap' }}>
            <small className="u-faint">{uiT(recipientStatusLabel(tuitionRecipient(coverage, r.studentId)?.status))}</small>
            {r.reviewState === 'recheck' && <Chip tone="amber">{uiT("Yêu cầu kiểm tra lại")}</Chip>}
            {r.reviewState === 'accepted' && <Chip tone="green">{uiT("Đã duyệt")}</Chip>}
          </div>
          {r.reviewNote && <small className="u-faint" style={{ fontSize: 11 }}>{uiT("Ghi chú:")}{' '}{r.reviewNote}</small>}
          <div className="u-row" style={{ flexWrap: 'wrap', gap: 6 }}>
            <Btn variant="soft" size="sm" disabled={loading || sending != null} onClick={() => remindStudent(r)}>
              {sending === r.id ? uiT("Đang xử lý…") : tuitionRecipient(coverage, r.studentId)?.status === 'READY' ? uiT("Duyệt & Nhắc phí") : uiT("Kiểm tra TK")}
            </Btn>
            <Btn variant="ghost" size="sm" icon={Sliders} onClick={() => openWhatIf(r)}>{uiT("Thử phương án")}</Btn>
            <Btn variant="ghost" size="sm" disabled={loading || sending != null} onClick={() => setRecheckTarget(r)}>{uiT("Kiểm tra lại")}</Btn>
          </div>
        </div>
      ),
    },
  ]

  const insightItems = RISKS.length > 0
    ? [
      highRiskList.length > 0
        ? `Hiện có ${highRiskList.length} học viên thuộc nhóm nguy cơ trễ hạn cao với tổng công nợ ${vnd(highRiskDebt)} — nên ưu tiên nhắc đóng phí hoặc trao đổi phương án chia đợt ngay trong tuần này.`
        : `Hiện có ${RISKS.length} học viên cần nhắc học phí với tổng công nợ ${vnd(total)}.`,
      readyTotalCount > 0
        ? `Có ${readyTotalCount} học viên đã sẵn sàng nhận thông báo trực tiếp trên ứng dụng${needPhoneCount > 0 ? `; ${needPhoneCount} hồ sơ còn lại nên liên hệ qua điện thoại hoặc tạo tài khoản phụ huynh` : ''}.`
        : 'Nên kích hoạt tài khoản nhận thông báo bên dưới để gửi nhắc học phí tự động nhanh hơn.',
    ]
    : ['Tình hình đóng học phí đang ổn định, chưa phát sinh hồ sơ có nguy cơ trễ hạn cao.']

  const simRiskInfo = simResult ? riskLevelInfo(simResult.riskLevel) : null
  const totalPages = Math.max(1, Math.ceil(RISKS.length / PAGE_SIZE))
  const safePage = Math.min(page, totalPages)
  const pageStart = (safePage - 1) * PAGE_SIZE
  const pagedRisks = RISKS.slice(pageStart, pageStart + PAGE_SIZE)
  const pagerText = RISKS.length > 0
    ? `Hiển thị ${pageStart + 1}–${Math.min(RISKS.length, pageStart + PAGE_SIZE)} / ${RISKS.length} hồ sơ nguy cơ`
    : 'Không có hồ sơ nguy cơ'

  return (
    <div className="u-page">
      <div className="u-row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
        <BackLink to="/hocphi">{uiT("Học phí")}</BackLink>
        <div className="u-row" style={{ gap: 8, flexWrap: 'wrap' }}>
          <span className="u-faint" style={{ fontSize: 12.5 }}>
            {aiMeta.available
              ? uiT("Phân tích Học phí & Công nợ đang hoạt động • {0}/{1} hồ sơ sẵn sàng nhận nhắc phí", undefined, { "0": readyTotalCount, "1": RISKS.length })
              : uiT("Đang hiển thị danh sách công nợ từ sổ học phí (chế độ dự phòng)")}
          </span>
          <TechDetailsButton
            title={uiT("Đánh giá độ tin cậy — Phân tích Học phí & Công nợ")}
            subtitle={uiT("Giải thích cách hệ thống chấm điểm nguy cơ trễ hạn và gợi ý phương án hỗ trợ")}
            items={[
              {
                label: uiT("Cách chấm điểm nguy cơ trễ hạn"),
                value: uiT("Tổng hợp nhiều mô hình phân tích lịch sử đóng phí & chuyên cần ({0})", undefined, { "0": aiMeta.model || 'Stacking Ensemble' }),
                hint: uiT("Kết hợp nhiều góc nhìn để hạn chế cảnh báo nhầm và nhận diện sớm ca có nguy cơ cao."),
              },
              {
                label: uiT("Cách giải thích nguyên nhân cảnh báo"),
                value: uiT("Tự động chỉ rõ từng yếu tố làm tăng hoặc giảm nguy cơ của từng học viên (SHAP)"),
                hint: uiT("Giúp Quản lý biết rõ lý do cảnh báo để trao đổi đúng trọng tâm với phụ huynh."),
              },
              {
                label: uiT("Giả lập phương án hỗ trợ (What-If)"),
                value: uiT("Ước tính mức giảm nguy cơ trễ hạn trước khi áp dụng ưu đãi hoặc nhắc chuyên cần"),
                hint: uiT("Cho phép thử trước các kịch bản hỗ trợ để chọn phương án hiệu quả nhất."),
              },
              {
                label: uiT("Tình trạng kết nối dịch vụ phân tích"),
                value: aiMeta.available ? uiT("Đang kết nối trực tiếp dịch vụ phân tích") : (aiMeta.reason || uiT("Chế độ dự phòng nội bộ")),
              },
            ]}
            note={uiT("Các thông số kỹ thuật trong dấu ngoặc được giữ nguyên để đối chiếu chuyên môn khi cần.")}
          />
        </div>
      </div>

      {error && <Notice tone="red" title={uiT("Chưa tải được danh sách và tài khoản người nhận")}><p role="alert">{uiT(error)}</p><Btn size="sm" onClick={() => refresh().catch(() => {})}>{uiT("Thử lại")}</Btn></Notice>}

      <div className="hp-alert">
        <TriangleAlert size={20} />
        <div>
          <strong>{RISKS.length}{' '}{uiT("học viên cần rà soát · tổng công nợ")}{' '}{uiT(vnd(total))}</strong>
          <small>{uiT("Ưu tiên liên hệ nhóm nguy cơ cao trước; bấm “Thử phương án” để xem cách hỗ trợ giúp phụ huynh đóng phí đúng hạn")}</small>
        </div>
      </div>

      <Card>
        <DataTable columns={columns} rows={pagedRisks} chevron={false} empty={uiT("Chưa có cảnh báo học phí cần rà soát.")} />
        {RISKS.length > 0 && <Pager text={pagerText} pages={totalPages} page={safePage} onPage={setPage} />}
        <ActionInsightBox items={insightItems} tone={highRiskList.length > 0 ? 'amber' : 'teal'} />
      </Card>

      {selectedIds.length > 0 && (
        <RecipientAccountsPanel
          students={coverage?.students ?? []}
          studentIds={selectedIds}
          loading={loading}
          onChanged={refresh}
        />
      )}

      {whatIfTarget && simForm && (
        <Dialog
          size="lg"
          title={uiT("Kịch bản hỗ trợ học phí — {0} ({1})", undefined, { "0": whatIfTarget.name, "1": whatIfTarget.code })}
          subtitle={uiT("Lớp {0} · Công nợ hiện tại {1}", undefined, { "0": whatIfTarget.className, "1": vnd(whatIfTarget.debt) })}
          onClose={() => { setWhatIfTarget(null); setSimForm(null); setSimResult(null) }}
        >
          <div className="u-form" style={{ paddingTop: 6 }}>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: 12 }}>
              <SelectField
                label={uiT("Tình trạng đóng phí kỳ gần nhất")}
                value={simForm.prev_cycle_status_2}
                onChange={(e) => setSimForm((f) => ({ ...f, prev_cycle_status_2: e.target.value }))}
                options={[
                  { value: 'OVERDUE', label: 'Đang quá hạn đóng phí' },
                  { value: 'PENDING', label: 'Chờ đến hạn đóng phí' },
                  { value: 'PAID', label: 'Đã hoàn tất đúng hạn' },
                ]}
              />

              <SelectField
                label={uiT("Tình trạng đóng phí kỳ trước đó")}
                value={simForm.prev_cycle_status_1}
                onChange={(e) => setSimForm((f) => ({ ...f, prev_cycle_status_1: e.target.value }))}
                options={[
                  { value: 'PAID', label: 'Đóng đúng hạn' },
                  { value: 'PENDING', label: 'Chờ đến hạn' },
                  { value: 'OVERDUE', label: 'Trễ hạn' },
                ]}
              />

              <TextField
                label={uiT("Số buổi vắng kỳ gần nhất (0–8)")}
                type="number"
                min={0}
                max={8}
                value={simForm.absent_sessions_prev}
                onChange={(e) => setSimForm((f) => ({ ...f, absent_sessions_prev: Math.max(0, Math.min(8, Number(e.target.value) || 0)) }))}
              />
            </div>

            <div className="u-row" style={{ flexWrap: 'wrap', gap: 14, justifyContent: 'space-between', alignItems: 'center' }}>
              <div className="u-row" style={{ gap: 18, flexWrap: 'wrap' }}>
                <CheckRow checked={Boolean(simForm.has_sibling)} onChange={(val) => setSimForm((f) => ({ ...f, has_sibling: val }))}>{uiT("Ưu đãi anh/chị/em ruột (10%)")}</CheckRow>
                <CheckRow checked={Boolean(simForm.has_deduction)} onChange={(val) => setSimForm((f) => ({ ...f, has_deduction: val }))}>{uiT("Áp dụng giảm trừ / hỗ trợ học phí")}</CheckRow>
              </div>
              <Btn size="sm" icon={Sparkles} disabled={simLoading} onClick={runWhatIfSimulation}>
                {simLoading ? uiT("Đang tính toán…") : uiT("Xem mức giảm rủi ro")}
              </Btn>
            </div>

            {simResult && simRiskInfo && (
              <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 12, padding: 14, display: 'grid', gap: 10 }}>
                <div className="u-row" style={{ justifyContent: 'space-between' }}>
                  <span>{uiT("Khả năng trễ hạn dự kiến sau điều chỉnh:")}</span>
                  <div className="u-row" style={{ gap: 8 }}>
                    <strong style={{ fontSize: 18, color: riskTone(simResult.riskLevel, simResult.overdueProbabilityPct) }}>
                      {simResult.overdueProbabilityPct}%
                    </strong>
                    <Chip tone={simRiskInfo.tone}>{uiT(simRiskInfo.label)}</Chip>
                  </div>
                </div>

                {Array.isArray(simResult.shapReasons) && simResult.shapReasons.length > 0 && (
                  <div>
                    <strong style={{ fontSize: 12.5 }}>{uiT("Yếu tố tác động chính:")}</strong>
                    <ul style={{ margin: '4px 0 0 18px', fontSize: 12.5 }}>
                      {simResult.shapReasons.map((item, i) => <li key={i}>{uiT(cleanBusinessText(item))}</li>)}
                    </ul>
                  </div>
                )}

                {Array.isArray(simResult.interventions) && simResult.interventions.length > 0 && (
                  <div>
                    <strong style={{ fontSize: 12.5 }}>{uiT("Gợi ý phương án hỗ trợ hiệu quả nhất:")}</strong>
                    <div style={{ display: 'grid', gap: 8, marginTop: 6 }}>
                      {simResult.interventions.map((iv, idx) => (
                        <div key={idx} style={{ background: '#fff', border: '1px solid #cbd5e1', borderRadius: 8, padding: '8px 12px', fontSize: 12.5 }}>
                          <div className="u-row" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 6 }}>
                            <strong>{uiT(cleanBusinessText(iv.intervention))}</strong>
                            <Chip tone="green">{uiT("Giảm")}{' '}{iv.risk_reduction_pct}% ({iv.original_risk_pct}% → {iv.simulated_risk_pct}%)</Chip>
                          </div>
                          {iv.parameter_change && (
                            <small className="u-faint">{uiT("Điều chỉnh áp dụng:")}{' '}{uiT(formatFriendlyParameterChange(iv.parameter_change))}</small>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </Dialog>
      )}

      <RecheckNoteDialog
        open={Boolean(recheckTarget)}
        title={uiT("Yêu cầu kiểm tra lại — {0}", undefined, { "0": recheckTarget?.name || '' })}
        subtitle={recheckTarget ? uiT("Mã {0} · Lớp {1} · Công nợ {2}", undefined, { "0": recheckTarget.code, "1": recheckTarget.className, "2": uiT(vnd(recheckTarget.debt)) }) : ''}
        defaultNote={uiT("Kiểm tra lại lịch sử điểm danh/giảm trừ trước khi gửi nhắc phí")}
        busy={sending != null && sending === recheckTarget?.id}
        onConfirm={submitRecheck}
        onClose={() => setRecheckTarget(null)}
      />
    </div>
  )
}
