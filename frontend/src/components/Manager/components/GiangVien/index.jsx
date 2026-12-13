import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Plus } from 'lucide-react'
import { Avatar, Btn, Card, Chip, DataTable, MiniStat, Pills } from '../../../../common/ui'
import { useManager } from '../../layout/ManagerContext'
import { ROLE_LABEL, STATUS, loadLecturers, lecturerStore } from './data'
import { createLecturer } from '../../../../api/lecturers'
import { apiError } from '../KhoaHoc/data'
import LecturerFormModal from './LecturerFormModal'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


const FILTERS = [{ value: 'all', label: 'Tất cả' }, { value: 'lecturer', label: 'Giảng viên' }, { value: 'assistant', label: 'Trợ giảng' }]

export default function GiangVien() {
  const { t: uiT } = useUiLanguage()

  const navigate = useNavigate()
  const { notify } = useManager()
  const lecturers = lecturerStore.use()
  useEffect(() => { loadLecturers().catch((error) => notify(apiError(error))) }, [])
  const [filter, setFilter] = useState('all')
  const [adding, setAdding] = useState(false)
  const rows = lecturers.filter((lecturer) => filter === 'all' || lecturer.role === filter)
  const count = (status) => lecturers.filter((lecturer) => lecturer.status === status).length

  const addNewLecturer = async (values) => {
    try {
      await createLecturer(values)
      await loadLecturers()
      setAdding(false)
      notify(`Đã thêm ${values.fullName}`)
    } catch (error) { notify(apiError(error)) }
  }

  const columns = [
    {
      key: 'name', label: 'Giảng viên', width: '21%',
      render: (lecturer) => (
        <div className="u-person">
          <Avatar name={lecturer.name} initial="last" size={34} tone="soft" />
          <div><strong>{lecturer.name}</strong><small>{lecturer.cert}</small></div>
        </div>
      ),
    },
    { key: 'role', label: 'Vai trò', width: '12%', render: (lecturer) => <Chip tone={lecturer.role === 'lecturer' ? 'blue' : 'gray'}>{uiT(ROLE_LABEL[lecturer.role])}</Chip> },
    { key: 'summary', label: 'Đang phụ trách', width: '23%', className: 'u-tight', translate: true },
    { key: 'hours', label: 'Giờ / tuần', width: '9%', render: (lecturer) => <strong>{lecturer.hours}h</strong> },
    {
      key: 'cells', label: 'Lịch hôm nay', width: '17%',
      render: (lecturer) => (
        <div className="gv-cells">
          {lecturer.cells.map((hasLesson, index) => <i key={index} className={hasLesson ? 'on' : ''} />)}
        </div>
      ),
    },
    { key: 'status', label: 'Trạng thái', width: '14%', render: (lecturer) => <Chip tone={STATUS[lecturer.status].tone}>{uiT(STATUS[lecturer.status].label)}</Chip> },
  ]

  return (
    <div className="u-page">
      <div className="u-grid u-grid--4">
        <MiniStat label={uiT("Tổng nhân sự")} value={lecturers.length} lg />
        <MiniStat label={uiT("Đang dạy lúc này")} value={count('teaching')} lg />
        <MiniStat label={uiT("Rảnh hôm nay")} value={count('free')} lg />
        <MiniStat label={uiT("Chưa nhận lớp")} value={count('none')} lg />
      </div>
      <div className="u-toolbar">
        <Pills items={FILTERS} value={filter} onChange={setFilter} />
        <span className="u-grow" />
        <Btn icon={Plus} onClick={() => setAdding(true)}>{uiT("Thêm giảng viên")}</Btn>
      </div>
      <Card>
        <DataTable columns={columns} rows={rows} onRowClick={(lecturer) => navigate(`/giangvien/${lecturer.id}`)} />
        <p className="gv-note" style={{ marginTop: 12 }}>{uiT("Mỗi ô nhỏ = 1 khung giờ trong ngày (07–09, 09–11, 13–15, 15–17, 17–19, 19–21)")}</p>
      </Card>
      {adding && <LecturerFormModal onSubmit={addNewLecturer} onClose={() => setAdding(false)} />}
    </div>
  )
}
