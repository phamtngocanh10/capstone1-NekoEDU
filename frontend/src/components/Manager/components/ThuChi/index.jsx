import { useEffect, useRef, useState } from 'react'
import { Banknote, CircleCheck, Download, Plus, ShieldAlert, ShieldCheck, TrendingUp, TriangleAlert, Users, Wallet } from 'lucide-react'
import { Avatar, Btn, Card, CardHead, Chip, FormModal, Pager, StatCard } from '../../../../common/ui'
import { todayText, vnd } from '../../../../common/format'
import { useManager } from '../../layout/ManagerContext'
import { getLedger, getPayroll, addLedgerEntry, encodeFiles, sqlDate, operationError } from '../../../../api/finance'
import PayrollDetail from './PayrollDetail'
import FinancialAiPanel from './FinancialAiPanel'
import { ROLE_LABEL, exportPayrollCsv, hoursText, minutesText, payrollStatus } from './payrollFormat'
import './payroll.css'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


const LEDGER_PAGE_SIZE = 15
const formatMillions = (amount) => `${Number(amount || 0).toFixed(1)}tr`
const currentMonth = () => new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Ho_Chi_Minh' }).slice(0, 7)
function ledgerMonthToIso(value) {
  const m = String(value || '').trim().match(/^(\d{2})\/(\d{4})$/)
  return m ? `${m[2]}-${m[1]}` : (/^\d{4}-\d{2}$/.test(String(value || '').trim()) ? String(value).trim() : null)
}

export default function ThuChi() {
  const { t: uiT } = useUiLanguage()

  const { notify } = useManager()
  const [ledger, setLedger] = useState([])
  const [totals, setTotals] = useState({ income: 0, expense: 0 })
  const [totalsVnd, setTotalsVnd] = useState({ income: 0, expense: 0 })
  const [cashflowAlert, setCashflowAlert] = useState(null)
  const [ledgerMonth, setLedgerMonth] = useState('')
  const [payroll, setPayroll] = useState([])
  const [categories, setCategories] = useState([])
  const [month, setMonth] = useState('')
  const [adding, setAdding] = useState(false)
  const [ledgerPage, setLedgerPage] = useState(1)
  const [selectedStaff, setSelectedStaff] = useState(null)
  const [payrollLoading, setPayrollLoading] = useState(true)
  const [payrollError, setPayrollError] = useState('')
  const ledgerRequest = useRef('')
  const submitting = useRef(false)
  const payrollRequest = useRef(0)
  const monthSynced = useRef(false)

  async function refreshLedger() {
    const data = await getLedger()
    setLedger(data.items || []); setTotals(data.totals || { income: 0, expense: 0 })
    setTotalsVnd(data.totalsVnd || {
      income: Math.round(Number(data.totals?.income || 0) * 1e6),
      expense: Math.round(Number(data.totals?.expense || 0) * 1e6),
    })
    setCashflowAlert(data.cashflowAlert || null)
    setCategories(data.categories || []); setLedgerMonth(data.month)
    const iso = ledgerMonthToIso(data.month) || currentMonth()
    if (!monthSynced.current) {
      monthSynced.current = true
      setMonth(iso)
    }
  }
  async function refreshPayroll(selectedMonth = month) {
    if (!selectedMonth) return
    const request = ++payrollRequest.current
    setPayrollLoading(true); setPayrollError('')
    try {
      const data = await getPayroll(selectedMonth)
      if (request === payrollRequest.current) setPayroll(data.items || [])
    } catch (error) {
      if (request === payrollRequest.current) { setPayroll([]); setPayrollError(operationError(error)) }
    } finally { if (request === payrollRequest.current) setPayrollLoading(false) }
  }
  useEffect(() => {
    refreshLedger().catch((error) => {
      if (!monthSynced.current) {
        monthSynced.current = true
        setMonth(currentMonth())
      }
      notify(operationError(error))
    })
  }, [])
  useEffect(() => {
    if (!month) return undefined
    refreshPayroll(month)
    return () => { payrollRequest.current += 1 }
  }, [month])
  const payTotal = payroll.reduce((total, staff) => total + Number(staff.pay || 0), 0)
  const missingRates = payroll.filter((staff) => staff.basis !== 'SESSION' && staff.payModel !== 'BASE_PLUS_EXTRA' && staff.rate == null).length
  const pendingPolicies = payroll.filter((staff) => staff.payModel === 'BASE_PLUS_EXTRA' && !staff.policyConfirmed && staff.status === 'DRAFT').length
  const knownPay = payroll.some((staff) => staff.pay != null)
  const provisional = payroll.some((staff) => staff.status === 'DRAFT' || staff.pay == null)

  async function addEntry(form) {
    if (submitting.current) return
    submitting.current = true
    const amount = Number(String(form.amount).replace(/[^\d-]/g, '')) || 0
    const isIncome = form.type === 'income'
    try {
      const saved = await addLedgerEntry({ type: form.type, date: sqlDate(form.date), amount,
        request_id: ledgerRequest.current, category: form.category, note: form.note, files: await encodeFiles([form.proof]) })
      await refreshLedger(); setLedgerPage(1); setAdding(false)
      if (!isIncome && saved?.cashflowAlert?.level === 'RED') {
        notify(`${saved.cashflowAlert.title} (bội chi ${vnd(saved.cashflowAlert.deficitVnd)}). Đã ghi nhận vào mục Thông báo quản trị!`)
      } else if (!isIncome && saved?.cashflowAlert?.level === 'YELLOW') {
        notify(`Đã ghi nhận khoản chi ${vnd(amount)} · ${saved.cashflowAlert.title} (${saved.cashflowAlert.ratioPct}%)`)
      } else {
        notify(`Đã ghi nhận ${isIncome ? 'khoản thu' : 'khoản chi'} ${vnd(amount)}`)
      }
    } catch (error) { notify(operationError(error)) }
    finally { submitting.current = false }
  }

  function exportSummary() {
    exportPayrollCsv(`Bang-luong-${month}.csv`, [
      ['Tháng', 'Mã nhân sự', 'Họ tên', 'Vai trò', 'Giờ theo lịch', 'Giờ được duyệt', 'Phút được duyệt', 'Buổi chờ duyệt', 'Lương/giờ (VNĐ)', 'Thưởng (VNĐ)', 'Khấu trừ (VNĐ)', 'Tổng lương (VNĐ)', 'Trạng thái', 'Cách tính', 'Lương cố định (VNĐ)', 'Lương/giờ lớp vượt (VNĐ)', 'Phút dạy lớp vượt', 'Chính sách đã xác nhận'],
      ...payroll.map((staff) => [month, staff.staffCode, staff.name, ROLE_LABEL[staff.role], staff.plannedHours, staff.monthHours, staff.approvedMinutes, staff.pendingCount,
        staff.basis === 'SESSION' || staff.payModel === 'BASE_PLUS_EXTRA' ? null : staff.rate, staff.bonus, staff.deduction, staff.pay, payrollStatus(staff), staff.basis === 'SESSION' ? 'Theo buổi' : staff.payModel === 'BASE_PLUS_EXTRA' ? 'Lương cố định + lớp vượt' : 'Theo giờ', staff.baseSalary, staff.extraRate, staff.extraMinutes, staff.payModel === 'BASE_PLUS_EXTRA' ? staff.policyConfirmed ? 'Có' : 'Chưa' : '']),
    ])
  }

  const computedAlert = (() => {
    if (cashflowAlert) return cashflowAlert
    const inc = Number(totalsVnd.income || 0)
    const exp = Number(totalsVnd.expense || 0)
    const ratioPct = inc > 0 ? Math.round((exp / inc) * 1000) / 10 : (exp > 0 ? 100 : 0)
    const deficitVnd = Math.max(0, exp - inc)
    const periodLabel = ledgerMonth || 'hiện hành'
    if (exp > inc) {
      return {
        level: 'RED',
        title: 'Cảnh báo: Chi thực tế đã vượt quá Thu thực tế',
        message: `Kỳ ${periodLabel} ghi nhận tổng chi ${vnd(exp)} vượt tổng thu ${vnd(inc)} — số tiền bội chi ${vnd(deficitVnd)} (tỷ lệ Chi/Thu ${ratioPct}%).`,
        deficitVnd,
        ratioPct,
        netVnd: inc - exp,
      }
    }
    if (ratioPct >= 80) {
      return {
        level: 'YELLOW',
        title: 'Cảnh báo: Chi phí đang tiệm cận ngưỡng thu',
        message: `Kỳ ${periodLabel} có tỷ lệ Chi/Thu thực tế đạt ${ratioPct}% (${vnd(exp)} / ${vnd(inc)}), phần dư còn lại ${vnd(inc - exp)}.`,
        deficitVnd: 0,
        ratioPct,
        netVnd: inc - exp,
      }
    }
    return {
      level: 'GREEN',
      title: 'Thu – Chi thực tế đang trong ngưỡng an toàn',
      message: `Kỳ ${periodLabel} có tỷ lệ Chi/Thu thực tế đạt ${ratioPct}% (dưới ngưỡng 80%), chênh lệch dương ${vnd(inc - exp)}.`,
      deficitVnd: 0,
      ratioPct,
      netVnd: inc - exp,
    }
  })()
  const isOverBudget = computedAlert.level === 'RED'
  const isNearLimit = computedAlert.level === 'YELLOW'
  const ledgerTotalPages = Math.max(1, Math.ceil(ledger.length / LEDGER_PAGE_SIZE))
  const safeLedgerPage = Math.min(ledgerPage, ledgerTotalPages)
  const ledgerStart = (safeLedgerPage - 1) * LEDGER_PAGE_SIZE
  const pagedLedger = ledger.slice(ledgerStart, ledgerStart + LEDGER_PAGE_SIZE)
  const ledgerPagerText = ledger.length > 0
    ? `Hiển thị ${ledgerStart + 1}–${Math.min(ledger.length, ledgerStart + LEDGER_PAGE_SIZE)} / ${ledger.length} giao dịch`
    : 'Chưa có giao dịch thu chi'

  return (
    <div className="u-page">
      {isOverBudget && (
        <div
          role="alert"
          style={{
            background: '#fef2f2',
            border: '1.5px solid #f87171',
            color: '#991b1b',
            borderRadius: 12,
            padding: '14px 16px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 12,
            flexWrap: 'wrap',
          }}
        >
          <div className="u-row" style={{ gap: 10, alignItems: 'flex-start' }}>
            <ShieldAlert size={22} style={{ flexShrink: 0, marginTop: 1 }} />
            <div>
              <strong style={{ display: 'block', fontSize: 14.5 }}>{uiT(computedAlert.title)}</strong>
              <span style={{ fontSize: 13 }}>{uiT(computedAlert.message)}</span>
            </div>
          </div>
          <Chip tone="red">{uiT("Bội chi:")}{' '}{vnd(computedAlert.deficitVnd)} ({computedAlert.ratioPct}%)</Chip>
        </div>
      )}

      {isNearLimit && (
        <div
          role="status"
          style={{
            background: '#fffbeb',
            border: '1.5px solid #fbbf24',
            color: '#92400e',
            borderRadius: 12,
            padding: '12px 16px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 12,
            flexWrap: 'wrap',
          }}
        >
          <div className="u-row" style={{ gap: 10, alignItems: 'flex-start' }}>
            <TriangleAlert size={20} style={{ flexShrink: 0, marginTop: 1 }} />
            <div>
              <strong style={{ display: 'block', fontSize: 14 }}>{uiT(computedAlert.title)}</strong>
              <span style={{ fontSize: 13 }}>{uiT(computedAlert.message)}</span>
            </div>
          </div>
          <Chip tone="amber">Chi/Thu: {computedAlert.ratioPct}%</Chip>
        </div>
      )}

      {!isOverBudget && !isNearLimit && ledgerMonth && (
        <div
          style={{
            background: '#f0fdf4',
            border: '1px solid #bbf7d0',
            color: '#166534',
            borderRadius: 10,
            padding: '9px 14px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 10,
            flexWrap: 'wrap',
            fontSize: 12.5,
          }}
        >
          <span className="u-row" style={{ gap: 8 }}>
            <ShieldCheck size={16} />
            <span>
              <strong>{uiT("Giám sát Thu – Chi thực tế (")}{ledgerMonth}):</strong> {uiT(computedAlert.message)}
            </span>
          </span>
          <Chip tone="green">{uiT("An toàn · Chi/Thu")}{' '}{computedAlert.ratioPct}%</Chip>
        </div>
      )}

      <div className="u-grid u-grid--4">
        <StatCard icon={Banknote} tone="green" accent="green" label={uiT("Thu tháng {0}", undefined, { "0": ledgerMonth || '—' })} value={formatMillions(totals.income)} deltaIcon={TrendingUp} />
        <StatCard icon={TriangleAlert} tone="red" accent="red" label={uiT("Chi tháng {0}", undefined, { "0": ledgerMonth || '—' })} value={formatMillions(totals.expense)} delta={ledgerMonth ? `Chi/Thu ${computedAlert.ratioPct}%` : undefined} deltaTone={isOverBudget ? 'red' : isNearLimit ? 'amber' : 'green'} />
        <StatCard icon={Users} tone="blue" accent="blue" label={uiT("Lương {0}GV/TA tháng {1}", undefined, { "0": provisional ? uiT('tạm tính ') : '', "1": month || '…' })} value={payrollLoading ? '…' : knownPay ? formatMillions(payTotal / 1e6) : uiT("Chưa xác định")} />
        <StatCard icon={Wallet} tone={isOverBudget ? 'red' : 'amber'} accent={isOverBudget ? 'red' : 'amber'} label={uiT("Chênh lệch thu chi tháng {0}", undefined, { "0": ledgerMonth || '—' })} value={formatMillions(totals.income - totals.expense)} delta={isOverBudget ? uiT("Bội chi {0}", undefined, { "0": formatMillions(computedAlert.deficitVnd / 1e6) }) : undefined} deltaTone={isOverBudget ? 'red' : 'green'} />
      </div>

      <FinancialAiPanel />

      <Card>
        <CardHead title={uiT("Bảng công & đối soát lương")}>
          <div className="payroll-toolbar">
            <label className="payroll-month">{uiT("Tháng")}{' '}<input aria-label={uiT("Tháng đối soát lương")} type="month" value={month} onChange={(event) => { if (/^\d{4}-\d{2}$/.test(event.target.value)) { setSelectedStaff(null); setMonth(event.target.value) } }} /></label>
            <Btn size="sm" variant="soft" icon={Download} disabled={payrollLoading || !payroll.length} onClick={exportSummary}>{uiT("Xuất bảng lương")}</Btn>
          </div>
        </CardHead>
        <p className="payroll-note">{uiT("Chọn từng giáo viên hoặc trợ giảng để duyệt giờ thực tế, đối soát và thanh toán lương.")}</p>
        {!payrollLoading && missingRates > 0 && <p className="payroll-feedback">{missingRates}{' '}{uiT("nhân sự chưa có mức lương theo giờ. Tổng tạm tính chưa bao gồm các khoản lương chưa xác định.")}</p>}
        {!payrollLoading && pendingPolicies > 0 && <p className="payroll-feedback">{pendingPolicies}{' '}{uiT("giáo viên cần xác nhận chính sách lương cố định và lớp vượt trước khi duyệt lương.")}</p>}
        {payrollError ? <div className="payroll-feedback" role="alert">{uiT(payrollError)}<Btn size="sm" variant="soft" onClick={() => refreshPayroll()}>{uiT("Thử lại")}</Btn></div> : (
          <div className="u-table-wrap" aria-busy={payrollLoading}>
            <table className="u-table payroll-table">
              <thead><tr><th>{uiT("Giáo viên / Trợ giảng")}</th><th>{uiT("Giờ theo lịch")}</th><th>{uiT("Giờ được duyệt")}</th><th>{uiT("Lương / giờ")}</th><th>{uiT("Thành tiền")}</th><th /></tr></thead>
              <tbody>
                {payrollLoading ? <tr><td colSpan={6}>{uiT("Đang tải bảng công…")}</td></tr> : payroll.map((staff) => (
                  <tr key={staff.id}>
                    <td><div className="u-person"><Avatar name={staff.name} initial="last" size={28} tone="soft" /><div><strong>{staff.name}</strong><small>{uiT(ROLE_LABEL[staff.role])} · {uiT(payrollStatus(staff))}</small></div></div></td>
                    <td>{uiT(hoursText(staff.plannedHours))}</td>
                    <td>{staff.basis === 'SESSION' ? uiT(hoursText(staff.monthHours)) : uiT(minutesText(staff.approvedMinutes))}</td>
                    <td>{staff.basis === 'SESSION' ? uiT("Theo buổi") : staff.payModel === 'BASE_PLUS_EXTRA' ? <><strong>{staff.baseSalary == null ? uiT("Chưa cấu hình") : uiT("{0}/tháng", undefined, { "0": vnd(staff.baseSalary) })}</strong><small className="payroll-cell-note">{uiT("Lớp vượt:")}{' '}{staff.extraRate == null ? uiT("Chưa cấu hình") : uiT("{0}/giờ", undefined, { "0": vnd(staff.extraRate) })}</small></> : staff.rate == null ? uiT("Chưa cấu hình") : vnd(staff.rate)}</td>
                    <td>
                      <strong>{staff.pay == null ? '—' : vnd(staff.pay)}</strong>
                      {Number(staff.bonus || 0) > 0 && (
                        <small className="payroll-cell-note">{uiT("Gồm thưởng +")}{vnd(staff.bonus)}{staff.adjustmentReason ? ` (${staff.adjustmentReason})` : ''}
                        </small>
                      )}
                      {Number(staff.deduction || 0) > 0 && (
                        <small className="payroll-cell-note">{uiT("Khấu trừ −")}{vnd(staff.deduction)}</small>
                      )}
                    </td>
                    <td><Btn size="sm" variant="soft" onClick={() => setSelectedStaff(staff)}>{uiT("Đối soát")}</Btn></td>
                  </tr>
                ))}
                {!payrollLoading && !payroll.length && <tr><td colSpan={6}>{uiT("Chưa có nhân sự trong tháng này.")}</td></tr>}
              </tbody>
            </table>
          </div>
        )}
        <div className="tc-total"><span>{uiT("Tổng lương")}{' '}{provisional ? uiT("tạm tính") : ''}{uiT("tháng")}{' '}{month || '…'}</span><b>{payrollLoading ? '…' : knownPay ? vnd(payTotal) : uiT("Chưa xác định")}</b></div>
      </Card>

      <Card>
        <CardHead title={uiT("Sổ thu chi gần đây ({0})", undefined, { "0": ledger.length })}><Btn size="sm" icon={Plus} onClick={() => { ledgerRequest.current = crypto.randomUUID(); setAdding(true) }}>{uiT("Thêm")}</Btn></CardHead>
        {pagedLedger.map((entry) => <div key={entry.id} className="tc-entry"><time>{entry.date}</time><strong>{entry.title}</strong><b className={entry.amount > 0 ? 'u-good' : 'u-bad'}>{entry.amount > 0 ? '+' : '−'}{vnd(Math.abs(entry.amount))}</b></div>)}
        {!ledger.length && <p className="u-faint" style={{ margin: '8px 0 0' }}>{uiT("Chưa có giao dịch nào được ghi nhận.")}</p>}
        {ledger.length > 0 && <Pager text={ledgerPagerText} pages={ledgerTotalPages} page={safeLedgerPage} onPage={setLedgerPage} />}
      </Card>

      {selectedStaff && <PayrollDetail key={`${month}-${selectedStaff.id}`} month={month} staff={selectedStaff} onClose={() => setSelectedStaff(null)} onChanged={async ({ paid } = {}) => {
        await refreshPayroll(); if (paid) await refreshLedger()
      }} />}

      {adding && <FormModal title={uiT("Thêm khoản thu / chi")} subtitle={uiT("Ghi nhận khoản thu hoặc chi vào sổ quỹ trung tâm")}
        fields={(values) => [
          { name: 'type', label: 'Loại khoản', type: 'radio', options: [{ value: 'income', label: 'Khoản thu' }, { value: 'expense', label: 'Khoản chi' }], cols: 2, resets: ['category'] },
          { name: 'date', label: 'Ngày', type: 'date' },
          { name: 'amount', label: 'Số tiền', icon: Banknote, placeholder: '0đ', required: true },
          { name: 'category', label: 'Danh mục', type: 'select', options: categories.filter((category) => category.txn_type === (values.type === 'income' ? 'INCOME' : 'EXPENSE')).map((category) => ({ value: String(category.id), label: category.name })), required: true },
          { name: 'note', label: 'Diễn giải', placeholder: 'VD: Thanh toán tiền điện nước', full: true },
          { name: 'proof', label: 'Chứng từ đính kèm', type: 'file', placeholder: 'Chọn hóa đơn / biên lai', hint: 'PDF, JPG, PNG' },
        ]}
        initial={{ type: 'expense', date: todayText(), category: String(categories.find((category) => category.txn_type === 'EXPENSE')?.id ?? '') }}
        submitLabel={uiT("Lưu khoản")} submitIcon={CircleCheck} cancelVariant="ghost" onSubmit={addEntry} onClose={() => setAdding(false)} />}
    </div>
  )
}
