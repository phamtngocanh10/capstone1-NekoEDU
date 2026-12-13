import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Trash2 } from 'lucide-react'
import { Avatar, BackLink, Btn, Card, CardHead, Chip, ConfirmDialog, DataTable, InfoGrid, MiniStat } from '../../../../common/ui'
import { usePageHeader, useManager } from '../../layout/ManagerContext'
import { STATUS as CLASS_STATUS } from '../KhoaHoc/data'
import { ROLE_LABEL, STATUS, TEACHING, lecturerStore, money, loadLecturers } from './data'
import { deleteLecturer, updateLecturer, assignClass as persistAssignment, stopTeaching as persistStop } from '../../../../api/lecturers'
import { apiError } from '../KhoaHoc/data'
import LecturerFormModal from './LecturerFormModal'
import AssignClassModal from './AssignClassModal'
import StopTeachingModal from './StopTeachingModal'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


// Figma 12.2 (hồ sơ) + 12.3 (sửa) + 12.5 (phân công lớp) + 12.7 (ngừng giảng dạy)
export default function HoSoGiangVien() {
  const { t: uiT } = useUiLanguage()

  const { lecturerId } = useParams()
  const navigate = useNavigate()
  const { notify } = useManager()
  const lecturer = lecturerStore.use().find((item) => item.id === lecturerId)
  const [modal, setModal] = useState(null)
  const deleting = useRef(false)
  const [deletePending, setDeletePending] = useState(false)
  useEffect(() => { loadLecturers().catch((error) => notify(apiError(error))) }, [lecturerId])
  usePageHeader(uiT("Hồ sơ giảng viên"), uiT("Thông tin cá nhân, chuyên môn và lớp đang phụ trách"))

  if (!lecturer) return <div className="u-page"><BackLink to="/giangvien">{uiT("Giảng viên")}</BackLink><Card>{uiT("Không tìm thấy giảng viên.")}</Card></div>
  const classes = TEACHING[lecturer.id] ?? []
  const close = () => setModal(null)
  const stopped = lecturer.status === 'stopped'

  async function saveProfile(values) {
    try {
      await updateLecturer(lecturer.id, values)
      await loadLecturers()
      close()
      notify('Đã cập nhật hồ sơ giảng viên')
    } catch (error) { notify(apiError(error)) }
  }

  async function assignClass(values) {
    try {
      await persistAssignment(lecturer.id, values)
      await loadLecturers()
      close()
      notify(`Đã phân công lớp cho ${lecturer.name}`)
    } catch (error) { notify(apiError(error)) }
  }

  async function stopTeaching(values) {
    try {
      await persistStop(lecturer.id, values)
      await loadLecturers()
      close()
      notify(`${lecturer.name} đã ngừng giảng dạy`)
      navigate('/giangvien')
    } catch (error) { notify(apiError(error)) }
  }

  async function deleteProfile() {
    if (deleting.current) return
    deleting.current = true
    setDeletePending(true)
    try {
      await deleteLecturer(lecturer.backendId ?? lecturer.id)
    } catch (error) {
      deleting.current = false
      setDeletePending(false)
      notify(uiT(apiError(error)))
      return
    }
    lecturerStore.set(items => items.filter(item => item.id !== lecturer.id))
    notify(uiT("Đã xóa hồ sơ nhân viên {0}.", undefined, { 0: lecturer.name }))
    navigate('/giangvien', { replace: true })
  }

  const columns = [
    { key: 'name', label: 'Lớp học', width: '27%', render: (classItem) => <strong>{classItem.name}</strong> },
    { key: 'room', label: 'Phòng', width: '12%' },
    { key: 'schedule', label: 'Lịch học', width: '27%' },
    { key: 'size', label: 'Sĩ số', width: '10%', render: (classItem) => <strong>{classItem.size}/{classItem.cap}</strong> },
    { key: 'status', label: 'Trạng thái', width: '16%', render: (classItem) => <Chip tone={CLASS_STATUS[classItem.status].tone}>{uiT(CLASS_STATUS[classItem.status].label)}</Chip> },
  ]

  return (
    <div className="u-page">
      <BackLink to="/giangvien">{uiT("Giảng viên")}</BackLink>

      <Card className="hv-profile">
        <Avatar name={lecturer.name} initial="last" size={56} tone="soft" />
        <div className="u-grow">
          <h2 translate="no">{lecturer.name}</h2>
          <p>{uiT("Mã GV:")}{' '}{lecturer.id} · {uiT(ROLE_LABEL[lecturer.role])} · {lecturer.cert} · {uiT(lecturer.contract)}</p>
          <Chip tone={STATUS[lecturer.status].tone}>{uiT(STATUS[lecturer.status].label)}</Chip>
        </div>
        <div className="u-row">
          <Btn variant="soft" onClick={() => setModal('edit')}>{uiT("Sửa hồ sơ")}</Btn>
          <Btn disabled={stopped} onClick={() => setModal('assign')}>{uiT("Phân công lớp")}</Btn>
          {stopped ? (
            <Btn variant="danger-soft" icon={Trash2} onClick={() => setModal('delete')}>{uiT("Xóa hồ sơ nhân viên")}</Btn>
          ) : (
            <Btn variant="outline-danger" onClick={() => setModal('stop')}>{uiT("Ngừng giảng dạy")}</Btn>
          )}
        </div>
      </Card>

      <div className="gv-info">
        <Card>
          <CardHead title={uiT("Thông tin cá nhân")} />
          <InfoGrid items={[
            { label: 'Họ và tên', value: lecturer.name }, { label: 'Ngày sinh', value: lecturer.birth },
            { label: 'Giới tính', value: lecturer.gender }, { label: 'Địa chỉ', value: lecturer.address },
            { label: 'SĐT', value: lecturer.phone }, { label: 'Email', value: lecturer.email },
          ]} />
        </Card>
        <Card>
          <CardHead title={uiT("Chuyên môn & hợp đồng")} />
          <InfoGrid items={[
            { label: 'Chuyên môn', value: lecturer.specialty }, { label: 'Chứng chỉ', value: lecturer.certificate },
            { label: 'Loại hợp đồng', value: lecturer.contract, translate: true }, { label: 'Lương theo giờ', value: money(lecturer.rate), translate: true },
            { label: 'Ngày vào làm', value: lecturer.joined }, { label: 'Tài khoản', value: lecturer.account },
          ]} />
        </Card>
      </div>

      <div className="u-grid u-grid--4">
        <MiniStat label={uiT("Giờ dạy tháng {0}", undefined, { "0": new Date().getMonth() + 1 })} value={`${lecturer.monthHours}h`} lg />
        <MiniStat label={uiT("Lớp phụ trách")} value={classes.length} lg />
        <MiniStat label={uiT("Đánh giá trung bình")} value={lecturer.rating} lg />
        <MiniStat label={uiT("Điểm danh đúng hạn")} value={lecturer.punctual} lg />
      </div>

      <Card>
        <CardHead title={uiT("Lớp đang phụ trách ({0})", undefined, { "0": classes.length })} action={uiT("Xem lịch dạy →")} to={`/giangvien/${lecturer.id}/lich`} />
        <DataTable columns={columns} rows={classes} onRowClick={(classItem) => navigate(`/khoahoc/${classItem.courseId}/lop/${classItem.id}`)} empty={uiT("Chưa phụ trách lớp nào")} />
      </Card>

      {modal === 'edit' && (
        <LecturerFormModal
          lecturer={lecturer}
          onClose={close}
          onSubmit={saveProfile}
        />
      )}
      {modal === 'assign' && (
        <AssignClassModal lecturer={lecturer} onClose={close} onSubmit={assignClass} />
      )}
      {modal === 'stop' && (
        <StopTeachingModal lecturer={lecturer} onClose={close} onConfirm={stopTeaching} />
      )}
      {modal === 'delete' && (
        <ConfirmDialog
          title={uiT("Xóa hồ sơ của {0}?", undefined, { 0: lecturer.name })}
          confirmLabel={deletePending ? uiT("Đang xử lý…") : uiT("Xóa hồ sơ nhân viên")}
          confirmIcon={Trash2}
          onClose={() => !deleting.current && close()}
          onConfirm={deleteProfile}
        >
          {uiT("Hồ sơ sẽ bị xóa vĩnh viễn và tài khoản liên kết sẽ bị vô hiệu hóa. Hệ thống sẽ chặn xóa nếu hồ sơ còn liên kết với dữ liệu nghiệp vụ.")}
        </ConfirmDialog>
      )}
    </div>
  )
}
