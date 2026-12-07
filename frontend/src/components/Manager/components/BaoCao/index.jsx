import { useEffect, useState } from 'react'
import {
  Banknote,
  BookOpen,
  Calendar,
  Download,
  FileSpreadsheet,
  Printer,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  TriangleAlert,
  UserCheck,
  Wallet,
} from 'lucide-react'
import { Btn, Card, CardHead, Chip, DataTable, MiniStat, Notice, Pills, StatCard } from '../../../../common/ui'
import { ActionInsightBox, cleanBusinessText, riskLevelInfo } from '../../../../common/aiCopy'
import { downloadText, vnd } from '../../../../common/format'
import DataSourceNotice from '../../../../common/DataSourceNotice'
import { useManager } from '../../layout/ManagerContext'
import { getExecutiveReport, operationError } from '../../../../api/finance'
import './baocao.css'

const formatPeriodOption = (type, code) => {
  if (!code) return '—'
  if (type === 'quarter') {
    const m = String(code).match(/^(\d{4})-Q(\d)$/)
    return m ? `Quý ${m[2]}/${m[1]}` : code
  }
  const m = String(code).match(/^(\d{4})-(\d{2})$/)
  return m ? `Tháng ${m[2]}/${m[1]}` : code
}

const csvCell = (value) => {
  const text = String(value ?? '')
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text
}

const toCsv = (headers, rows) => [
  headers.map(csvCell).join(','),
  ...rows.map((r) => r.map(csvCell).join(',')),
].join('\n')

const shortMillions = (amount) => `${(Number(amount || 0) / 1e6).toFixed(1)}tr`

export default function BaoCao() {
  const { notify } = useManager()
  const [periodType, setPeriodType] = useState('month')
  const [period, setPeriod] = useState('')
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [exporting, setExporting] = useState(false)
  const [rev, setRev] = useState(0)

  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    const params = { period_type: periodType }
    if (period) params.period = period
    getExecutiveReport(params)
      .then((data) => {
        if (!active) return
        setReport(data)
        if (!period || (data.period && data.period !== period && data.periodType === periodType)) {
          setPeriod(data.period || '')
        }
      })
      .catch((err) => {
        if (active) setError(operationError(err))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [periodType, period, rev])

  function handleSwitchType(nextType) {
    if (nextType === periodType) return
    const avail = report?.availablePeriods?.[nextType === 'quarter' ? 'quarters' : 'months'] || []
    setPeriodType(nextType)
    setPeriod(avail[0] || '')
  }

  function exportSectionCsv(sectionKey) {
    if (!report) return
    const tag = report.period || 'ky-hien-hanh'
    if (sectionKey === 'academic') {
      const ac = report.academic
      downloadText(
        `Bao-cao-hoc-vu-${tag}.csv`,
        toCsv(
          ['Chương trình', 'Số lớp đang hoạt động', 'Sĩ số đang học', 'Sức chứa tối đa', 'Tỷ lệ lấp đầy (%)'],
          [
            ...(ac.classDistribution || []).map((g) => [g.groupName, g.classCount, g.studentCount, g.capacity, g.fillRatePct]),
            ['Tổng trung tâm', ac.totalClasses, ac.activeStudents, ac.totalCapacity, ac.fillRatePct],
          ],
        ),
      )
      notify('Đã xuất báo cáo Học vụ & Chuyên cần (CSV)')
      return
    }
    if (sectionKey === 'tuition') {
      const tu = report.tuition
      downloadText(
        `Bao-cao-hoc-phi-cong-no-${tag}.csv`,
        toCsv(
          ['Mã HV', 'Họ tên', 'Lớp', 'Công nợ (VNĐ)', 'Mức nguy cơ', 'Xác suất trễ hạn (%)', 'Nguyên nhân chính'],
          (tu.riskStudents || []).map((r) => [
            r.code,
            r.name,
            r.className,
            r.debt,
            riskLevelInfo(r.riskLevel).label,
            r.overdueProbabilityPct ?? '—',
            cleanBusinessText(r.reason),
          ]),
        ),
      )
      notify('Đã xuất báo cáo Học phí & Công nợ (CSV)')
      return
    }
    if (sectionKey === 'finance') {
      const fi = report.finance
      downloadText(
        `Bao-cao-tai-chinh-thu-chi-${tag}.csv`,
        toCsv(
          ['Tháng', 'Tổng thu (VNĐ)', 'Tổng chi (VNĐ)', 'Chênh lệch (VNĐ)', 'Tỷ lệ Chi/Thu (%)'],
          (fi.monthlySeries || []).map((m) => [m.month, m.incomeVnd, m.expenseVnd, m.netVnd, m.ratioPct]),
        ),
      )
      notify('Đã xuất báo cáo Tài chính Thu – Chi (CSV)')
      return
    }
    if (sectionKey === 'admissions') {
      const ad = report.admissions
      downloadText(
        `Bao-cao-tuyen-sinh-duy-tri-${tag}.csv`,
        toCsv(
          ['Kênh tuyển sinh', 'Tỷ lệ chuyển đổi (%)', 'Đã nhập học', 'Tổng khách tư vấn'],
          (ad.sources || []).map((s) => [s.label || s.name, s.value ?? s.ratePct, s.enrolled ?? s.converted ?? '', s.leadCount ?? s.total ?? '']),
        ),
      )
      notify('Đã xuất báo cáo Tuyển sinh & Duy trì (CSV)')
      return
    }
    // Full executive CSV
    const ac = report.academic
    const tu = report.tuition
    const fi = report.finance
    const ad = report.admissions
    downloadText(
      `Bao-cao-tong-hop-NEKO-EDU-${tag}.csv`,
      toCsv(
        ['Mảng nghiệp vụ', 'Chỉ tiêu', 'Giá trị', 'Ghi chú'],
        [
          ['Học vụ & Chuyên cần', 'Sĩ số đang học', `${ac.activeStudents} HV`, `${ac.totalClasses} lớp đang hoạt động`],
          ['Học vụ & Chuyên cần', 'Tỷ lệ chuyên cần kỳ', ac.attendanceRatePct != null ? `${ac.attendanceRatePct}%` : 'Chưa có buổi điểm danh', `${ac.presentCount}/${ac.totalAttendanceRecords} lượt có mặt`],
          ['Học vụ & Chuyên cần', 'Tỷ lệ lấp đầy lớp', `${ac.fillRatePct}%`, `${ac.activeStudents}/${ac.totalCapacity} chỗ`],
          ['Học phí & Công nợ', 'Thực thu đã xác minh', vnd(tu.verifiedCollectedVnd), report.periodLabel],
          ['Học phí & Công nợ', 'Đang chờ kế toán đối soát', vnd(tu.pendingVerificationVnd), report.periodLabel],
          ['Học phí & Công nợ', 'Tổng đã nhận trong kỳ', vnd(tu.totalCollectedVnd), `${tu.paymentCount} giao dịch`],
          ['Học phí & Công nợ', 'Tổng công nợ chưa tất toán', vnd(tu.totalUnpaidDebtVnd), `${tu.unpaidStudents} hồ sơ`],
          ['Học phí & Công nợ', 'Công nợ học phí quá hạn', vnd(tu.overdueDebtVnd), `${tu.overdueStudents} học viên cần nhắc`],
          ['Tài chính Thu – Chi', 'Tổng thu sổ quỹ', vnd(fi.incomeVnd), report.periodLabel],
          ['Tài chính Thu – Chi', 'Tổng chi sổ quỹ', vnd(fi.expenseVnd), report.periodLabel],
          ['Tài chính Thu – Chi', 'Chênh lệch Thu – Chi', vnd(fi.netVnd), `Tỷ lệ Chi/Thu ${fi.expenseRatioPct}%`],
          ['Tài chính Thu – Chi', 'Trạng thái cảnh báo bội chi', fi.cashflowAlert?.title || 'An toàn', fi.cashflowAlert?.message || ''],
          ['Tuyển sinh & Duy trì', 'Tỷ lệ chuyển đổi khách tư vấn', ad.conversionRateText, 'Toàn trung tâm'],
          ['Tuyển sinh & Duy trì', 'Tỷ lệ tái đăng ký', ad.retentionRatePct != null ? `${ad.retentionRatePct}%` : '—', 'Chu kỳ khóa gần nhất'],
          ['Tuyển sinh & Duy trì', 'Tỷ lệ nghỉ học lịch sử', ad.dropoutRatePct != null ? `${ad.dropoutRatePct}%` : '—', `${ad.dropoutRiskCount} HV đang có nguy cơ`],
          ['Tuyển sinh & Duy trì', 'Dự báo học viên mới kỳ tới', `${ad.forecastNextMonthNew} HV (1 tháng) / ${ad.forecast3MonthsNew} HV (3 tháng)`, `Tổng dự kiến khóa tới ${ad.forecastNextCourseTotal} HV`],
        ],
      ),
    )
    notify(`Đã xuất Báo cáo tổng hợp ${report.periodLabel} (CSV)`)
  }

  async function exportExecutiveExcel() {
    if (!report || exporting) return
    setExporting(true)
    try {
      const { default: ExcelJS } = await import('exceljs')
      const wb = new ExcelJS.Workbook()
      wb.creator = 'NEKO EDU'
      wb.created = new Date()

      const addStyledSheet = (name, headers, rows) => {
        const ws = wb.addWorksheet(name)
        ws.addRow(headers)
        const head = ws.getRow(1)
        head.font = { bold: true, color: { argb: 'FFFFFFFF' } }
        head.fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FF0F766E' } }
        rows.forEach((r) => ws.addRow(r))
        ws.columns.forEach((col) => {
          let maxLen = 14
          col.eachCell({ includeEmpty: true }, (cell) => {
            maxLen = Math.max(maxLen, Math.min(48, String(cell.value ?? '').length + 3))
          })
          col.width = maxLen
        })
      }

      const ac = report.academic
      const tu = report.tuition
      const fi = report.finance
      const ad = report.admissions

      addStyledSheet('1. Tong hop', ['Mảng nghiệp vụ', 'Chỉ tiêu', 'Giá trị', 'Ghi chú'], [
        ['Kỳ báo cáo', report.periodLabel, `${report.startDate} → ${report.endDate}`, `Dữ liệu cập nhật đến ${report.dataAsOf || '—'}`],
        ['Học vụ & Chuyên cần', 'Sĩ số đang học', ac.activeStudents, `${ac.totalClasses} lớp đang hoạt động (${ac.fillRatePct}% lấp đầy)`],
        ['Học vụ & Chuyên cần', 'Tỷ lệ chuyên cần', ac.attendanceRatePct != null ? `${ac.attendanceRatePct}%` : '—', `${ac.presentCount}/${ac.totalAttendanceRecords} lượt có mặt`],
        ['Học phí & Công nợ', 'Thực thu đã xác minh (VNĐ)', tu.verifiedCollectedVnd, report.periodLabel],
        ['Học phí & Công nợ', 'Đang chờ đối soát (VNĐ)', tu.pendingVerificationVnd, report.periodLabel],
        ['Học phí & Công nợ', 'Tổng công nợ chưa tất toán (VNĐ)', tu.totalUnpaidDebtVnd, `${tu.unpaidStudents} hồ sơ`],
        ['Học phí & Công nợ', 'Công nợ quá hạn (VNĐ)', tu.overdueDebtVnd, `${tu.overdueStudents} học viên`],
        ['Tài chính Thu – Chi', 'Tổng thu sổ quỹ (VNĐ)', fi.incomeVnd, report.periodLabel],
        ['Tài chính Thu – Chi', 'Tổng chi sổ quỹ (VNĐ)', fi.expenseVnd, `Chi/Thu ${fi.expenseRatioPct}%`],
        ['Tài chính Thu – Chi', 'Chênh lệch Thu – Chi (VNĐ)', fi.netVnd, fi.cashflowAlert?.title || 'An toàn'],
        ['Tuyển sinh & Duy trì', 'Tỷ lệ chuyển đổi khách tư vấn', ad.conversionRateText, ''],
        ['Tuyển sinh & Duy trì', 'Tỷ lệ tái đăng ký (%)', ad.retentionRatePct ?? '—', ''],
        ['Tuyển sinh & Duy trì', 'Học viên nguy cơ nghỉ học', ad.dropoutRiskCount, `Tỷ lệ lịch sử ${ad.dropoutRatePct ?? '—'}%`],
      ])

      addStyledSheet(
        '2. Hoc vu & Chuyen can',
        ['Chương trình', 'Số lớp', 'Sĩ số đang học', 'Sức chứa', 'Tỷ lệ lấp đầy (%)'],
        (ac.classDistribution || []).map((g) => [g.groupName, g.classCount, g.studentCount, g.capacity, g.fillRatePct]),
      )

      addStyledSheet(
        '3. Hoc phi & Nguy co',
        ['Mã HV', 'Họ tên', 'Lớp', 'Công nợ (VNĐ)', 'Mức nguy cơ', 'Xác suất trễ (%)', 'Nguyên nhân chính'],
        (tu.riskStudents || []).map((r) => [
          r.code,
          r.name,
          r.className,
          r.debt,
          riskLevelInfo(r.riskLevel).label,
          r.overdueProbabilityPct ?? '—',
          cleanBusinessText(r.reason),
        ]),
      )

      addStyledSheet(
        '4. Tai chinh Thu Chi',
        ['Danh mục chi phí', 'Số tiền (VNĐ)', 'Tỷ trọng (%)'],
        (fi.expenseBreakdown || []).map((c) => [c.category, c.amountVnd, c.sharePct]),
      )

      addStyledSheet(
        '5. Tuyen sinh & Duy tri',
        ['Học viên cần quan tâm', 'Mức nguy cơ', 'Xác suất nghỉ (%)', 'Dấu hiệu ghi nhận'],
        (ad.dropoutRiskSample || []).map((d) => [d.name, d.level, d.probPct ?? '—', cleanBusinessText(d.why)]),
      )

      const buffer = await wb.xlsx.writeBuffer()
      const blob = new Blob([buffer], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `Bao-cao-tong-hop-NEKO-EDU-${report.period || 'ky'}.xlsx`
      link.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
      notify(`Đã xuất Báo cáo tổng hợp ${report.periodLabel} (Excel .xlsx)`)
    } catch (err) {
      notify(err?.message || 'Không thể xuất tệp Excel.')
    } finally {
      setExporting(false)
    }
  }

  const periodOptions = report?.availablePeriods?.[periodType === 'quarter' ? 'quarters' : 'months'] || []
  const ac = report?.academic || {}
  const tu = report?.tuition || {}
  const fi = report?.finance || {}
  const ad = report?.admissions || {}
  const alert = fi.cashflowAlert || { level: 'GREEN', title: 'Thu – Chi an toàn', message: '' }

  const classColumns = [
    { key: 'groupName', label: 'Chương trình', width: '28%', render: (r) => <strong>{r.groupName}</strong> },
    { key: 'classCount', label: 'Số lớp', width: '16%', render: (r) => `${r.classCount} lớp` },
    { key: 'studentCount', label: 'Sĩ số', width: '20%', render: (r) => `${r.studentCount} / ${r.capacity} HV` },
    {
      key: 'fillRatePct',
      label: 'Tỷ lệ lấp đầy',
      width: '36%',
      render: (r) => (
        <div className="u-row" style={{ gap: 8 }}>
          <div className="bc-bar-track" style={{ flex: 1 }}>
            <div className="bc-bar-fill" style={{ width: `${Math.min(100, r.fillRatePct)}%` }} />
          </div>
          <strong style={{ minWidth: 42, textAlign: 'right' }}>{r.fillRatePct}%</strong>
        </div>
      ),
    },
  ]

  const riskColumns = [
    { key: 'name', label: 'Học viên', width: '28%', render: (r) => <div><strong>{r.name}</strong><small className="u-faint" style={{ display: 'block' }}>{r.code} · {r.className}</small></div> },
    { key: 'debt', label: 'Công nợ', width: '20%', render: (r) => <strong className="u-bad">{vnd(r.debt)}</strong> },
    {
      key: 'riskLevel',
      label: 'Mức nguy cơ',
      width: '20%',
      render: (r) => {
        const info = riskLevelInfo(r.riskLevel)
        return <Chip tone={info.tone}>{info.label}{r.overdueProbabilityPct != null ? ` (${r.overdueProbabilityPct}%)` : ''}</Chip>
      },
    },
    { key: 'reason', label: 'Yếu tố ghi nhận', width: '32%', render: (r) => <span style={{ fontSize: 12.5 }}>{cleanBusinessText(r.reason) || 'Đang quá hạn thanh toán'}</span> },
  ]

  const financeSeriesColumns = [
    { key: 'month', label: 'Tháng', width: '18%', render: (r) => <strong>{formatPeriodOption('month', r.month)}</strong> },
    { key: 'incomeVnd', label: 'Tổng thu', width: '22%', render: (r) => <span className="u-good">{vnd(r.incomeVnd)}</span> },
    { key: 'expenseVnd', label: 'Tổng chi', width: '22%', render: (r) => vnd(r.expenseVnd) },
    { key: 'netVnd', label: 'Chênh lệch', width: '22%', render: (r) => <strong className={r.netVnd >= 0 ? 'u-good' : 'u-bad'}>{r.netVnd >= 0 ? '+' : '−'}{vnd(Math.abs(r.netVnd))}</strong> },
    {
      key: 'ratioPct',
      label: 'Chi/Thu',
      width: '16%',
      render: (r) => <Chip tone={r.ratioPct >= 100 ? 'red' : r.ratioPct >= 80 ? 'amber' : 'green'}>{r.ratioPct}%</Chip>,
    },
  ]

  const insights = []
  if (report) {
    if (alert.level === 'RED') {
      insights.push(`Khẩn cấp: ${alert.message} Cần rà soát cắt giảm chi phí biến đổi và tăng tốc thu hồi công nợ quá hạn ngay.`)
    } else if (alert.level === 'YELLOW') {
      insights.push(`${alert.message} Nên siết kiểm soát khoản chi mới và thúc đẩy đối soát các khoản thu đang chờ xác nhận.`)
    } else {
      insights.push(`Tài chính ${report.periodLabel} giữ cân đối tốt (tỷ lệ Chi/Thu ${fi.expenseRatioPct}%, thặng dư ${vnd(fi.netVnd)}).`)
    }
    if ((tu.overdueStudents || 0) > 0 || (tu.pendingVerificationVnd || 0) > 0) {
      const parts = []
      if ((tu.overdueStudents || 0) > 0) {
        parts.push(`nhắc đóng ${tu.overdueStudents} học viên quá hạn (${vnd(tu.overdueDebtVnd)})`)
      }
      if ((tu.pendingVerificationVnd || 0) > 0) {
        parts.push(`xác nhận ${vnd(tu.pendingVerificationVnd)} đang chờ đối soát`)
      }
      insights.push(`Ưu tiên ${parts.join(' và ')} để tối ưu dòng tiền.`)
    }
    if ((ad.dropoutRiskCount || 0) > 0) {
      insights.push(`Phối hợp giáo viên chủ nhiệm chăm sóc sớm ${ad.dropoutRiskCount} học viên có nguy cơ nghỉ học nhằm giữ tỷ lệ tái đăng ký ổn định ở mức ${ad.retentionRatePct ?? '—'}%.`)
    }
  }

  return (
    <div className="u-page">
      <div className="bc-print-head">
        <h1>BÁO CÁO TỔNG HỢP ĐIỀU HÀNH — NEKO EDU</h1>
        <p>Kỳ báo cáo: {report?.periodLabel || '—'} ({report?.startDate} đến {report?.endDate}) · Dữ liệu cập nhật đến {report?.dataAsOf || '—'}</p>
      </div>

      {report && <div className="bc-no-print"><DataSourceNotice source={report.dataSource} asOf={report.dataAsOf} /></div>}

      <Card pad={false} className="bc-no-print">
        <div className="bc-toolbar">
          <div className="bc-filters">
            <Pills
              value={periodType}
              onChange={handleSwitchType}
              items={[
                { value: 'month', label: 'Theo tháng' },
                { value: 'quarter', label: 'Theo quý' },
              ]}
            />
            <label className="bc-select">
              <Calendar size={15} />
              <span>Kỳ xem:</span>
              <select
                aria-label="Chọn kỳ báo cáo"
                value={period}
                onChange={(e) => setPeriod(e.target.value)}
                disabled={loading || !periodOptions.length}
              >
                {periodOptions.map((code) => (
                  <option key={code} value={code}>{formatPeriodOption(periodType, code)}</option>
                ))}
              </select>
            </label>
          </div>

          <div className="bc-actions">
            <Btn size="sm" variant="ghost" icon={RefreshCw} disabled={loading} onClick={() => setRev((v) => v + 1)}>Làm mới</Btn>
            <Btn size="sm" variant="soft" icon={Download} disabled={!report} onClick={() => exportSectionCsv('summary')}>Xuất CSV tổng hợp</Btn>
            <Btn size="sm" variant="soft" icon={FileSpreadsheet} disabled={!report || exporting} onClick={exportExecutiveExcel}>
              {exporting ? 'Đang xuất…' : 'Xuất Excel tổng hợp'}
            </Btn>
            <Btn size="sm" icon={Printer} disabled={!report} onClick={() => window.print()}>In báo cáo</Btn>
          </div>
        </div>
      </Card>

      {error && (
        <Notice tone="red" title="Chưa tải được dữ liệu Báo cáo tổng hợp">
          <p>{error}</p>
          <Btn size="sm" onClick={() => setRev((v) => v + 1)}>Thử lại</Btn>
        </Notice>
      )}

      {loading && !report && <Notice tone="blue" title="Đang tổng hợp số liệu báo cáo điều hành…" />}

      {report && (
        <>
          <div className={`bc-alert bc-alert--${alert.level === 'RED' ? 'red' : alert.level === 'YELLOW' ? 'amber' : 'green'}`} role={alert.level === 'RED' ? 'alert' : 'status'}>
            <div className="u-row" style={{ gap: 10, alignItems: 'flex-start' }}>
              {alert.level === 'RED' ? <ShieldAlert size={20} /> : alert.level === 'YELLOW' ? <TriangleAlert size={20} /> : <ShieldCheck size={20} />}
              <div>
                <strong style={{ display: 'block', fontSize: 14 }}>{alert.title}</strong>
                <span style={{ fontSize: 13 }}>{alert.message}</span>
              </div>
            </div>
            <Chip tone={alert.level === 'RED' ? 'red' : alert.level === 'YELLOW' ? 'amber' : 'green'}>
              {alert.level === 'RED' ? `Bội chi ${vnd(alert.deficitVnd)}` : `Chi/Thu ${fi.expenseRatioPct}%`}
            </Chip>
          </div>

          <div className="u-grid u-grid--4">
            <StatCard
              icon={UserCheck}
              label="Sĩ số đang học"
              value={`${ac.activeStudents} HV`}
              delta={`${ac.totalClasses} lớp · ${ac.fillRatePct}% lấp đầy`}
              deltaTone="blue"
            />
            <StatCard
              icon={Wallet}
              tone="green"
              accent="green"
              label={`Thực thu đã xác minh (${report.periodLabel})`}
              value={vnd(tu.verifiedCollectedVnd)}
              delta={tu.pendingVerificationVnd > 0 ? `Chờ đối soát ${shortMillions(tu.pendingVerificationVnd)}` : undefined}
              deltaTone="amber"
            />
            <StatCard
              icon={Banknote}
              tone={fi.netVnd < 0 ? 'red' : 'blue'}
              accent={fi.netVnd < 0 ? 'red' : 'blue'}
              label={`Chênh lệch Thu – Chi (${report.periodLabel})`}
              value={`${fi.netVnd >= 0 ? '+' : '−'}${shortMillions(Math.abs(fi.netVnd))}`}
              delta={`Chi/Thu ${fi.expenseRatioPct}%`}
              deltaTone={alert.level === 'RED' ? 'red' : alert.level === 'YELLOW' ? 'amber' : 'green'}
            />
            <StatCard
              icon={Sparkles}
              tone="amber"
              accent="amber"
              label="Tỷ lệ tái đăng ký"
              value={ad.retentionRatePct != null ? `${ad.retentionRatePct}%` : '—'}
              delta={`Chuyển đổi ${ad.conversionRateText}`}
              deltaTone="green"
              deltaIcon={TrendingUp}
            />
          </div>

          <div className="bc-section-grid">
            {/* Mảng 1: Học vụ & Chuyên cần */}
            <Card>
              <CardHead
                title="1. Học vụ & Chuyên cần"
                sub={`Phân bổ lớp học và tình hình chuyên cần trong ${report.periodLabel}`}
              >
                <div className="u-row bc-no-print" style={{ gap: 6 }}>
                  <Btn size="sm" variant="ghost" icon={Download} onClick={() => exportSectionCsv('academic')}>CSV</Btn>
                  <Btn size="sm" variant="soft" to="/khoahoc">Chi tiết</Btn>
                </div>
              </CardHead>

              <div className="u-grid u-grid--3" style={{ marginBottom: 14 }}>
                <MiniStat label="Chuyên cần trong kỳ" value={ac.attendanceRatePct != null ? `${ac.attendanceRatePct}%` : '—'} tone="success" />
                <MiniStat label="Có mặt / Tổng lượt" value={`${ac.presentCount}/${ac.totalAttendanceRecords}`} />
                <MiniStat label="Vắng (Có phép / Không phép)" value={`${ac.excusedCount} / ${ac.unexcusedCount}`} tone={ac.unexcusedCount > 0 ? 'danger' : undefined} />
              </div>

              <DataTable columns={classColumns} rows={ac.classDistribution || []} rowKey="groupCode" chevron={false} empty="Chưa có dữ liệu phân bổ lớp." />
            </Card>

            {/* Mảng 3: Tài chính Thu – Chi */}
            <Card>
              <CardHead
                title="2. Tài chính Thu – Chi"
                sub={`Tổng hợp sổ quỹ thực tế và cơ cấu chi phí trong ${report.periodLabel}`}
              >
                <div className="u-row bc-no-print" style={{ gap: 6 }}>
                  <Btn size="sm" variant="ghost" icon={Download} onClick={() => exportSectionCsv('finance')}>CSV</Btn>
                  <Btn size="sm" variant="soft" to="/thuchi">Chi tiết</Btn>
                </div>
              </CardHead>

              <div className="u-grid u-grid--3" style={{ marginBottom: 14 }}>
                <MiniStat label="Tổng thu sổ quỹ" value={vnd(fi.incomeVnd)} tone="success" />
                <MiniStat label="Tổng chi sổ quỹ" value={vnd(fi.expenseVnd)} tone={alert.level === 'RED' ? 'danger' : undefined} />
                <MiniStat label="Chênh lệch ròng" value={`${fi.netVnd >= 0 ? '+' : '−'}${vnd(Math.abs(fi.netVnd))}`} tone={fi.netVnd < 0 ? 'danger' : 'success'} />
              </div>

              {(fi.expenseBreakdown || []).length > 0 && (
                <div style={{ marginBottom: 14 }}>
                  <strong style={{ fontSize: 13 }}>Cơ cấu chi phí theo danh mục ({report.periodLabel}):</strong>
                  <div className="bc-bar-list">
                    {fi.expenseBreakdown.map((item) => (
                      <div key={item.category} className="bc-bar-item">
                        <div className="bc-bar-item__head">
                          <span>{item.category}</span>
                          <strong>{vnd(item.amountVnd)} ({item.sharePct}%)</strong>
                        </div>
                        <div className="bc-bar-track">
                          <div className="bc-bar-fill" style={{ width: `${Math.min(100, item.sharePct)}%`, background: '#d97706' }} />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <DataTable columns={financeSeriesColumns} rows={fi.monthlySeries || []} rowKey="month" chevron={false} empty="Chưa có lịch sử thu chi." />
            </Card>
          </div>

          {/* Mảng 2: Học phí & Công nợ */}
          <Card>
            <CardHead
              title="3. Học phí & Công nợ"
              sub={`Đối soát thực thu ${report.periodLabel} và nhóm học viên ưu tiên nhắc đóng phí`}
            >
              <div className="u-row bc-no-print" style={{ gap: 6 }}>
                <Btn size="sm" variant="ghost" icon={Download} onClick={() => exportSectionCsv('tuition')}>Xuất CSV Học phí</Btn>
                <Btn size="sm" variant="soft" to="/hocphi/nguy-co">Danh sách nguy cơ ({tu.riskCount})</Btn>
              </div>
            </CardHead>

            <div className="u-grid u-grid--4" style={{ marginBottom: 14 }}>
              <MiniStat label="Thực thu đã xác minh" value={vnd(tu.verifiedCollectedVnd)} accent="var(--success-fill)" />
              <MiniStat label="Đang chờ kế toán đối soát" value={vnd(tu.pendingVerificationVnd)} accent="var(--warning-fill)" />
              <MiniStat label="Tổng công nợ chưa tất toán" value={vnd(tu.totalUnpaidDebtVnd)} delta={`${tu.unpaidStudents} hồ sơ`} deltaTone="red" accent="var(--danger)" />
              <MiniStat label="Công nợ quá hạn cần nhắc" value={vnd(tu.overdueDebtVnd)} delta={`${tu.overdueStudents} học viên`} deltaTone="red" accent="#b91c1c" />
            </div>

            <DataTable
              columns={riskColumns}
              rows={(tu.riskStudents || []).slice(0, 8)}
              rowKey="code"
              chevron={false}
              empty="Không có học viên nào thuộc nhóm nguy cơ trễ hạn."
            />
          </Card>

          {/* Mảng 4: Tuyển sinh & Duy trì */}
          <Card>
            <CardHead
              title="4. Tuyển sinh & Duy trì học viên"
              sub="Tổng hợp hiệu quả kênh tuyển sinh, tỷ lệ tái đăng ký và theo dõi giữ chân học viên"
            >
              <div className="u-row bc-no-print" style={{ gap: 6 }}>
                <Btn size="sm" variant="ghost" icon={Download} onClick={() => exportSectionCsv('admissions')}>Xuất CSV Tuyển sinh</Btn>
                <Btn size="sm" variant="soft" to="/tuyensinh">Chi tiết</Btn>
              </div>
            </CardHead>

            <div className="u-grid u-grid--4" style={{ marginBottom: 14 }}>
              <MiniStat label="Tỷ lệ chuyển đổi khách tư vấn" value={ad.conversionRateText} accent="#1a6fc9" />
              <MiniStat label="Tỷ lệ tái đăng ký" value={ad.retentionRatePct != null ? `${ad.retentionRatePct}%` : '—'} accent="var(--success-fill)" />
              <MiniStat label="Nguy cơ nghỉ học hiện tại" value={`${ad.dropoutRiskCount} HV`} delta={ad.dropoutRatePct != null ? `Lịch sử ${ad.dropoutRatePct}%` : undefined} deltaTone="amber" accent="var(--danger)" />
              <MiniStat label="Dự báo học viên mới kỳ tới" value={`+${ad.forecastNextMonthNew} HV`} delta={`3 tháng: +${ad.forecast3MonthsNew} HV`} deltaTone="blue" accent="var(--primary)" />
            </div>

            <div className="bc-section-grid">
              <div>
                <strong style={{ fontSize: 13, display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                  <BookOpen size={15} /> Hiệu quả chuyển đổi theo kênh tư vấn
                </strong>
                <div className="bc-bar-list">
                  {(ad.sources || []).slice(0, 5).map((s, idx) => (
                    <div key={`${s.label || s.name}-${idx}`} className="bc-bar-item">
                      <div className="bc-bar-item__head">
                        <span>{cleanBusinessText(s.label || s.name)}</span>
                        <strong>{s.value ?? s.ratePct}%{(s.enrolled != null && s.leadCount != null) ? ` (${s.enrolled}/${s.leadCount})` : (s.sub ? ` (${s.sub})` : '')}</strong>
                      </div>
                      <div className="bc-bar-track">
                        <div className="bc-bar-fill" style={{ width: `${Math.min(100, Number(s.value ?? s.ratePct ?? 0))}%`, background: '#1a6fc9' }} />
                      </div>
                    </div>
                  ))}
                  {!(ad.sources || []).length && <p className="u-faint" style={{ margin: 0 }}>Chưa có dữ liệu nguồn tư vấn.</p>}
                </div>
              </div>

              <div>
                <strong style={{ fontSize: 13, display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                  <TriangleAlert size={15} /> Học viên ưu tiên chăm sóc giữ chân
                </strong>
                <div style={{ display: 'grid', gap: 8, marginTop: 10 }}>
                  {(ad.dropoutRiskSample || []).slice(0, 5).map((d, idx) => (
                    <div key={`drop-${idx}`} style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 9, padding: '8px 12px', fontSize: 12.5 }}>
                      <div className="u-row" style={{ justifyContent: 'space-between', gap: 6, flexWrap: 'wrap' }}>
                        <strong>{d.name}</strong>
                        <Chip tone={d.level === 'Cao' ? 'red' : 'amber'}>{d.level}{d.probPct != null ? ` · ${d.probPct}%` : ''}</Chip>
                      </div>
                      <small className="u-faint">{cleanBusinessText(d.why)}</small>
                    </div>
                  ))}
                  {!(ad.dropoutRiskSample || []).length && <p className="u-faint" style={{ margin: 0 }}>Chưa có học viên nào trong danh sách cảnh báo nghỉ học.</p>}
                </div>
              </div>
            </div>

            <ActionInsightBox items={insights} tone={alert.level === 'GREEN' ? 'teal' : 'amber'} />
          </Card>
        </>
      )}
    </div>
  )
}
