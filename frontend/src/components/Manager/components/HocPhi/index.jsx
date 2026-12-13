import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CircleCheck, Clock, Download, Receipt, Sparkles, TrendingDown, TrendingUp, Wallet } from 'lucide-react'
import { Btn, Card, Chip, DataTable, Pager, Pills, SearchBox, StatCard } from '../../../../common/ui'
import { downloadText, norm, vnd } from '../../../../common/format'
import { useManager } from '../../layout/ManagerContext'
import { FILTERS, STATUS } from './data'
import { getTuition, getTuitionRisks, operationError } from '../../../../api/finance'
import DataSourceNotice from '../../../../common/DataSourceNotice'
import { ActionInsightBox } from '../../../../common/aiCopy'
import TuitionPolicyDraft from './TuitionPolicyDraft'
import TuitionCalculatorCard from './TuitionCalculatorCard'
import DiscountPoliciesCard from './DiscountPoliciesCard'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


// Figma 14.0 — Học phí & công nợ
export default function HocPhi() {
  const { t: uiT } = useUiLanguage()

  const navigate = useNavigate()
  const { notify } = useManager()
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('all')
  const [page, setPage] = useState(1)
  const PAGE_SIZE = 30
  const [feeRows, setFeeRows] = useState([])
  const [stats, setStats] = useState({})
  const [risks, setRisks] = useState([])
  const [snapshot, setSnapshot] = useState({})
  useEffect(() => {
    Promise.all([getTuition(), getTuitionRisks()]).then(([fees, riskData]) => {
      setFeeRows(fees.items); setStats(fees.stats); setRisks(riskData.items)
      setSnapshot({ source: fees.dataSource, asOf: fees.dataAsOf })
    }).catch((error) => notify(operationError(error)))
  }, [])
  const searchText = norm(query)
  const rows = feeRows.filter((student) => {
    const matchesStatus = filter === 'all' || student.status === filter
    const matchesSearch = norm(`${student.name} ${student.className} ${student.id} ${student.invoiceCode}`).includes(searchText)
    return matchesStatus && matchesSearch
  })
  useEffect(() => { setPage(1) }, [query, filter])
  const totalPages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE))
  const safePage = Math.min(page, totalPages)
  const pagedRows = rows.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)
  const pendingTotal = feeRows.reduce((sum, row) => sum + Number(row.pendingAmount || 0), 0)
  const pendingNote = pendingTotal > 0
    ? `Gồm ${(pendingTotal / 1e6).toFixed(1).replace('.', ',')}tr chờ đối soát`
    : undefined

  function exportReport() {
    const header = ['Học viên', 'Lớp', 'Học phí kỳ này', 'Đã nhận', 'Trong đó chờ đối soát', 'Còn phải đóng', 'Hạn đóng', 'Trạng thái'].map(label => uiT(label)).join(',')
    const reportRows = rows.map((student) => [
      student.name,
      student.className,
      student.fee,
      student.paid,
      student.pendingAmount ?? 0,
      Math.max(0, student.fee - student.paid),
      student.due,
      STATUS[student.status].label,
    ].join(','))
    downloadText('Bao-cao-hoc-phi.csv', [header, ...reportRows].join('\n'))
    notify('Đã xuất báo cáo học phí (CSV)')
  }

  function viewPaymentHistory(student) {
    navigate('/hocphi/lich-su', { state: { student } })
  }

  const columns = [
    { key: 'name', label: 'Học viên', width: '17%', render: (r) => <strong>{r.name}</strong> },
    { key: 'className', label: 'Lớp', width: '17%', className: 'u-tight' },
    { key: 'fee', label: 'Học phí kỳ này', width: '15%', render: (r) => vnd(r.fee) },
    { key: 'paid', label: 'Đã nhận', width: '13%', render: (r) => <div>{vnd(r.paid)}{r.pendingAmount > 0 && <small className="u-faint" style={{ display: 'block' }}>{uiT("Chờ đối soát:")}{' '}{vnd(r.pendingAmount)}</small>}</div> },
    { key: 'debt', label: 'Còn nợ', width: '14%', render: (r) => <strong className={r.fee - r.paid > 0 ? 'u-bad' : ''}>{vnd(Math.max(0, r.fee - r.paid))}</strong> },
    { key: 'due', label: 'Hạn đóng', width: '12%' },
    { key: 'status', label: 'Trạng thái', width: '12%', render: (r) => <Chip tone={STATUS[r.status].tone}>{uiT(STATUS[r.status].label)}</Chip> },
  ]

  return (
    <div className="u-page">
      <DataSourceNotice {...snapshot} />
      <TuitionPolicyDraft />
      <TuitionCalculatorCard />
      <div className="u-grid u-grid--4">
        <StatCard
          icon={Wallet}
          tone="green"
          accent="green"
          label={snapshot.asOf ? uiT("Đã thu tháng {0}/{1}", undefined, { "0": snapshot.asOf.slice(5, 7), "1": snapshot.asOf.slice(0, 4) }) : uiT("Đã thu tháng này")}
          value={vnd(stats.collected ?? 0)}
          delta={pendingNote}
          deltaTone={pendingNote ? 'amber' : 'green'}
          deltaIcon={pendingNote ? undefined : TrendingUp}
        />
        <StatCard icon={Receipt} tone="red" accent="red" label={uiT("Tổng công nợ chưa tất toán")} value={vnd(stats.debt ?? 0)} delta={uiT("{0} hồ sơ", undefined, { "0": stats.debt_count ?? 0 })} deltaTone="red" deltaIcon={TrendingDown} />
        <StatCard icon={Clock} tone="amber" accent="amber" label={uiT("Sắp đến hạn (7 ngày)")} value={uiT("{0} học viên", undefined, { "0": stats.soon_count ?? 0 })} />
        <StatCard icon={CircleCheck} tone="blue" accent="blue" label={uiT("Đã tất toán")} value={`${stats.settled ?? 0}/${stats.invoice_count ?? 0}`} />
      </div>

      <div className="hp-ai">
        <h5>{uiT("Phân tích Học phí & Công nợ ·")}{' '}{risks.length}{' '}{uiT("hồ sơ cần lưu ý")}</h5>
        <div className="hp-ai__row">
          <span className="u-iconcircle"><Sparkles size={14} /></span>{risks.length}{' '}{uiT("học viên có nguy cơ chậm học phí cần ưu tiên nhắc đóng")}<Btn variant="soft" size="sm" to="/hocphi/nguy-co">{uiT("Xem danh sách")}</Btn>
        </div>
        <div className="hp-ai__row">
          <span className="u-iconcircle"><Sparkles size={14} /></span>{uiT("Xem thông báo học phí đang chờ duyệt gửi phụ huynh")}<Btn size="sm" to="/hocphi/duyet-thong-bao">{uiT("Duyệt gửi")}</Btn>
        </div>
      </div>

      <div className="u-toolbar">
        <SearchBox value={query} onChange={setQuery} placeholder={uiT("Tìm học viên, mã hóa đơn...")} />
        <Pills items={FILTERS} value={filter} onChange={setFilter} />
        <span className="u-grow" />
        <Btn to="/hocphi/xac-nhan-thanh-toan" icon={CircleCheck}>{uiT("Xác nhận thanh toán")}</Btn>
        <Btn variant="soft" icon={Download} onClick={exportReport}>{uiT("Xuất báo cáo")}</Btn>
      </div>

      <Card>
        <DataTable columns={columns} rows={pagedRows} rowKey="invoiceId" onRowClick={viewPaymentHistory} />
        <Pager
          text={rows.length
            ? uiT("Hiển thị {0}–{1} / {2} hóa đơn", undefined, { "0": (safePage - 1) * PAGE_SIZE + 1, "1": Math.min(safePage * PAGE_SIZE, rows.length), "2": rows.length })
            : uiT("Không có hóa đơn phù hợp")}
          pages={totalPages}
          page={safePage}
          onPage={setPage}
        />
        <ActionInsightBox
          tone={(stats.debt_count ?? 0) > 0 ? 'amber' : 'teal'}
          items={(stats.debt_count ?? 0) > 0
            ? `Hiện còn ${stats.debt_count} hồ sơ chưa tất toán với tổng công nợ ${vnd(stats.debt ?? 0)}${(stats.soon_count ?? 0) > 0 ? ` và ${stats.soon_count} học viên sắp đến hạn trong 7 ngày tới` : ''} — nên gửi nhắc phí sớm để giữ dòng tiền ổn định.`
            : 'Tất cả hóa đơn trong kỳ đã được theo dõi đầy đủ, tiếp tục duy trì lịch nhắc trước hạn 5–7 ngày.'}
        />
      </Card>

      <DiscountPoliciesCard />
    </div>
  )
}
