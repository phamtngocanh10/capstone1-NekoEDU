import { useNavigate } from 'react-router-dom'
import { useEffect, useState } from 'react'
import {
  CalendarDays, ChevronRight, ClipboardList, CreditCard, MessageSquare, Sparkles,
  TrendingDown, TrendingUp, TriangleAlert, Upload, UserCheck,
} from 'lucide-react'
import { Avatar, Card, CardHead, Chip, DataTable, StatCard } from '../../../../common/ui'
import { useManager } from '../../layout/ManagerContext'
import { getDashboard } from '../../../../api/dashboard'
import { operationError } from '../../../../api/finance'
import DataSourceNotice from '../../../../common/DataSourceNotice'
import { useLanguage as useUiLanguage, Translation as UiTranslation } from "../../../../i18n/LanguageContext";


const RECENT_ICONS = { fee: CreditCard, upload: Upload, student: UserCheck, chat: MessageSquare }

const CLASS_COLUMNS = [
  { key: 'name', label: 'Lớp học', width: '24%', render: (r) => <strong>{r.name}</strong> },
  { key: 'teacher', label: 'Giảng viên', width: '19%' },
  { key: 'room', label: 'Phòng', width: '10%' },
  { key: 'time', label: 'Giờ', width: '17%' },
  { key: 'size', label: 'Sĩ số', width: '8%' },
  {
    key: 'done',
    label: 'Điểm danh',
    width: '22%',
    render: (r) => <UiTranslation>{uiT => (<Chip tone={r.done ? 'green' : 'amber'}>{r.done ? uiT("Đã điểm danh") : uiT("Chưa điểm danh")}</Chip>)}</UiTranslation>,
  },
]

export default function TongQuan() {
  const { t: uiT } = useUiLanguage()

  const navigate = useNavigate()
  const { notify } = useManager()
  const [data, setData] = useState({ students: 0, classes: [], overdue: 0, overdueStudents: 0, requests: [], recent: [], alert: null })
  useEffect(() => { getDashboard().then(setData).catch((error) => notify(operationError(error))) }, [])
  const TODAY_CLASSES = data.classes
  const REQUESTS = data.requests
  const RECENT = data.recent

  return (
    <div className="u-page">
      <DataSourceNotice source={data.dataSource} asOf={data.dataAsOf} />
      <div className="u-grid u-grid--4">
        <StatCard icon={UserCheck} label={uiT("Học viên đang học")} value={data.students} deltaIcon={TrendingUp} />
        <StatCard icon={CalendarDays} tone="blue" accent="blue" label={uiT("Lớp học hôm nay")} value={uiT("{0} lớp", undefined, { "0": TODAY_CLASSES.length })} />
        <StatCard
          icon={TriangleAlert}
          tone="red"
          accent="red"
          label={uiT("Học phí quá hạn")}
          value={`${(data.overdue / 1000000).toFixed(1)}tr`}
          delta={uiT("{0} hồ sơ", undefined, { "0": data.overdueStudents })}
          deltaTone="red"
          deltaIcon={TrendingDown}
        />
        <StatCard icon={ClipboardList} tone="amber" accent="amber" label={uiT("Đơn từ chờ duyệt")} value={uiT("{0} đơn", undefined, { "0": REQUESTS.length })} />
      </div>

      <div className="dash-ai">
        <span className="dash-ai__icon"><Sparkles size={16} /></span>
        <div>
          <strong>{uiT(data.alert?.title ?? 'Chưa có cảnh báo học phí')}</strong>
          <small>{uiT(data.alert?.detail ?? 'Chưa có dữ liệu cảnh báo cần rà soát')}</small>
        </div>
        <button type="button" className="u-link dash-ai__link" onClick={() => navigate('/hocphi/nguy-co')}>{uiT("Xem chi tiết")}{' '}<ChevronRight size={15} />
        </button>
      </div>

      <div className="dash-cols">
        <Card>
          <CardHead title={uiT("Lớp học hôm nay")} action={uiT("Xem lịch đầy đủ")} to="/lichphancong" />
          <DataTable columns={CLASS_COLUMNS} rows={TODAY_CLASSES} chevron={false} maxHeight={290} />
        </Card>

        <div className="dash-side">
          <Card>
            <CardHead
              title={uiT("Đơn từ chờ duyệt")}
              action={REQUESTS.length > 0 && REQUESTS.every((r) => String(r.id).startsWith('payment-')) ? uiT("Xác nhận học phí") : uiT("Xem tất cả")}
              to={REQUESTS.length > 0 && REQUESTS.every((r) => String(r.id).startsWith('payment-')) ? '/hocphi/xac-nhan-thanh-toan' : '/dontu'}
            />
            <ul className="u-list u-scroll-y" style={{ maxHeight: 220 }}>
              {!REQUESTS.length && <li className="u-faint">{uiT("Chưa có đơn từ chờ duyệt.")}</li>}
              {REQUESTS.map((r) => {
                const targetPath = String(r.id).startsWith('payment-') ? '/hocphi/xac-nhan-thanh-toan' : '/dontu'
                return (
                  <li
                    key={r.id}
                    role="button"
                    tabIndex={0}
                    style={{ cursor: 'pointer' }}
                    onClick={() => navigate(targetPath)}
                    onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); navigate(targetPath) } }}
                  >
                    <Avatar name={r.name} tone="soft" />
                    <strong className="u-grow">{r.name}</strong>
                    <Chip tone={String(r.id).startsWith('payment-') ? 'amber' : 'green'}>{uiT(r.status)}</Chip>
                  </li>
                )
              })}
            </ul>
          </Card>

          <Card>
            <CardHead title={uiT("Thông báo gần đây")} />
            <ul className="u-list u-scroll-y" style={{ maxHeight: 260 }}>
              {!RECENT.length && <li className="u-faint">{uiT("Chưa có thông báo gần đây.")}</li>}
              {RECENT.map((n) => {
                const Icon = RECENT_ICONS[n.icon]
                return (
                  <li key={n.id}>
                    <span className="u-iconcircle"><Icon size={14} /></span>
                    <div>
                      <strong>{n.text}</strong>
                      <small>{n.time}</small>
                    </div>
                  </li>
                )
              })}
            </ul>
          </Card>
        </div>
      </div>
    </div>
  )
}
