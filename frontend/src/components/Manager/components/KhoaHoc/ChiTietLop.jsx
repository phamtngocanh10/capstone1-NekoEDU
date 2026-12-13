import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Trash2 } from 'lucide-react'
import { Avatar, BackLink, Btn, Card, Chip, ConfirmDialog, DataTable, Pager, Progress, SearchBox } from '../../../../common/ui'
import { downloadText, norm } from '../../../../common/format'
import { usePageHeader, useManager } from '../../layout/ManagerContext'
import { academicStore, apiError, loadAcademic, STATUS } from './data'

import { deactivateClass, getClass } from '../../../../api/courses'
import DeleteClassDialog from './DeleteClassDialog'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


const TODAY = { present: ['green', 'Có mặt'], late: ['amber', 'Đi muộn'], absent: ['red', 'Vắng'], pending: ['gray', 'Chưa điểm danh'] }

// Figma 10.2 — Chi tiết lớp học
export default function ChiTietLop() {
  const { t: uiT } = useUiLanguage()

  const { courseId, classId } = useParams()
  const navigate = useNavigate()
  const { notify } = useManager()
  usePageHeader(uiT("Chi tiết lớp học"), uiT("Giảng viên, điểm danh và danh sách học viên"))
  const { courses } = academicStore.use()
  const course = courses.find((item) => item.id === courseId) ?? { id: courseId, name: '' }
  const [classInfo, setClassInfo] = useState(null)
  useEffect(() => {
    let active = true
    getClass(classId).then((item) => { if (active) setClassInfo(item) }).catch((error) => {
      if (!active) return
      notify(apiError(error))
      if (error.response?.status === 404) navigate(`/khoahoc/${courseId}`, { replace: true })
    })
    loadAcademic().catch((error) => notify(apiError(error)))
    return () => { active = false }
  }, [classId, courseId, navigate, notify])
  const [query, setQuery] = useState('')
  const [confirmingCancel, setConfirmingCancel] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [cancelling, setCancelling] = useState(false)
  const searchText = norm(query)
  const roster = classInfo?.roster ?? []
  const rows = roster.filter((student) => norm(`${student.name} ${student.id}`).includes(searchText))

  const exportList = () => {
    const header = ['Mã HV', 'Họ và tên', 'Chuyên cần', 'Điểm gần nhất'].map(label => uiT(label)).join(',')
    const studentRows = roster.map((student) => (
      `${student.id},${student.name},${student.rate},${student.score}`
    ))
    downloadText(`DS-${classInfo.id}.csv`, [header, ...studentRows].join('\n'))
    notify('Đã xuất danh sách học viên của lớp')
  }

  function viewStudent(student) {
    navigate(`/hocvien/${student.id}`, {
      state: {
        backTo: `/khoahoc/${course.id}/lop/${classInfo.id}`,
        backLabel: classInfo.name,
        student: { name: student.name, className: classInfo.name },
      },
    })
  }
  const columns = [
    {
      key: 'name', label: 'Học viên', width: '30%',
      render: (student) => (
        <div className="u-person">
          <Avatar name={student.name} initial="last" tone="soft" />
          <div><strong>{student.name}</strong><small>{student.id}</small></div>
        </div>
      ),
    },
    { key: 'today', label: 'Điểm danh hôm nay', width: '20%', render: (student) => <Chip tone={TODAY[student.today][0]}>{TODAY[student.today][1]}</Chip> },
    { key: 'rate', label: 'Chuyên cần', width: '16%' },
    { key: 'score', label: 'Điểm giữa kỳ', width: '14%' },
    { key: 'fee', label: 'Học phí', width: '14%', render: (student) => <Chip tone={student.fee === 'paid' ? 'green' : 'red'}>{student.fee === 'paid' ? uiT("Đã đóng") : student.fee === 'overdue' ? uiT("Quá hạn") : uiT("Chưa thanh toán")}</Chip> },
  ]

  if (!classInfo) return null

  const isCancelled = classInfo.statusCode === 'CANCELLED'
  const canCancelClass = !isCancelled && classInfo.statusCode !== 'COMPLETED' && Number(classInfo.size || 0) === 0

  async function handleCancelClass() {
    if (cancelling) return
    setCancelling(true)
    try {
      await deactivateClass(classInfo.backendId ?? classInfo.id)
      await loadAcademic()
      setConfirmingCancel(false)
      notify(uiT("Đã hủy lớp {0}", undefined, { "0": classInfo.name }))
      navigate(`/khoahoc/${course.id}`)
    } catch (error) {
      setConfirmingCancel(false)
      notify(apiError(error))
    } finally {
      setCancelling(false)
    }
  }

  return (
    <div className="u-page">
      <BackLink to={`/khoahoc/${course.id}`}>{course.name}</BackLink>

      <Card className="kh-head">
        <div className="u-grow">
          <h2>{classInfo.name}</h2>
          <Chip tone={isCancelled ? 'red' : STATUS[classInfo.status].tone}>{isCancelled ? uiT("Đã hủy") : uiT(STATUS[classInfo.status].label)}</Chip>
          <p>{uiT("Khóa")}{' '}{course.name}{' '}{uiT("· Phòng")}{' '}{classInfo.room} · {classInfo.days}, {classInfo.range}</p>
        </div>
        {isCancelled ? (
          <Btn variant="danger-soft" icon={Trash2} onClick={() => setDeleteTarget(classInfo)}>{uiT("Xóa lớp")}</Btn>
        ) : (
          <Btn
            variant="ghost"
            icon={Trash2}
            disabled={!canCancelClass || cancelling}
            title={canCancelClass ? uiT("Hủy lớp chưa có học viên ghi danh") : uiT("Chỉ hủy được lớp chưa có học viên ghi danh và chưa hoàn thành.")}
            onClick={() => setConfirmingCancel(true)}
          >
            {uiT("Hủy lớp")}
          </Btn>
        )}
        <Btn variant="soft" onClick={() => navigate(`/lichphancong/${new Date().toISOString().slice(0, 10)}?slot=${classInfo.range.replace('–', '-')}`)}>{uiT("Xem điểm danh")}</Btn>
        <Btn onClick={() => navigate(`/diemdanh/lop/${classInfo.id}`)}>{uiT("Xem bảng điểm")}</Btn>
      </Card>

      <div className="kh-info">
        <Card>
          <h4>{uiT("Giảng viên & trợ giảng")}</h4>
          <div className="kh-teacher"><Avatar name={classInfo.teacher} initial="last" size={34} /><div><strong>{classInfo.teacher}</strong><small>{uiT("Giảng viên chính ·")}{' '}{classInfo.teacherContact ?? '—'}</small></div></div>
          <div className="kh-teacher"><Avatar name={classInfo.assistant} initial="last" size={34} tone="green" /><div><strong>{classInfo.assistant}</strong><small>{uiT("Trợ giảng ·")}{' '}{classInfo.assistantContact ?? '—'}</small></div></div>
        </Card>
        <Card>
          <h4>{uiT("Điểm danh hôm nay")}</h4>
          <Chip tone={classInfo.todayStatus === 'done' ? 'green' : 'gray'} size="lg">{classInfo.todayStatus === 'done' ? uiT("Đã điểm danh") : classInfo.todayStatus === 'none' ? uiT("Chưa có buổi học hôm nay") : uiT("Chưa điểm danh")}</Chip>
          <p className="kh-today">{uiT("Buổi")}{' '}{classInfo.completed}/{classInfo.sessionCount} · {classInfo.range}</p>
          <Progress value={roster.filter((item) => ['present', 'late'].includes(item.today)).length} max={Math.max(roster.length, 1)} color="var(--success-fill)" large label={uiT("Tỉ lệ có mặt")} />
          <p className="u-muted" style={{ marginTop: 8, fontSize: 11 }}>{uiT("Có mặt")}{' '}{roster.filter((item) => item.today === 'present').length}{' '}{uiT("· Muộn")}{' '}{roster.filter((item) => item.today === 'late').length}{' '}{uiT("· Vắng")}{' '}{roster.filter((item) => item.today === 'absent').length}</p>
        </Card>
        <Card>
          <h4>{uiT("Thông tin lớp")}</h4>
          <dl className="u-info">
            <div><dt>{uiT("Sĩ số")}</dt><dd>{classInfo.size} / {classInfo.cap}</dd></div>
            <div><dt>{uiT("Khai giảng")}</dt><dd>{classInfo.start}</dd></div>
            <div><dt>{uiT("Đã học")}</dt><dd>{classInfo.completed} / {classInfo.sessionCount}{' '}{uiT("buổi")}</dd></div>
            <div><dt>{uiT("Học phí / 8 buổi")}</dt><dd>{classInfo.fee == null ? uiT("Chưa có chính sách") : uiT("{0}đ", undefined, { "0": classInfo.fee.toLocaleString('vi-VN') })}</dd></div>
          </dl>
        </Card>
      </div>

      <Card>
        <div className="kh-roster-head">
          <h3>{uiT("Danh sách học viên (")}{classInfo.size})</h3>
          <SearchBox small value={query} onChange={setQuery} placeholder={uiT("Tìm học viên...")} />
          <Btn variant="ghost" size="md" onClick={exportList}>{uiT("Xuất DS")}</Btn>
        </div>
        <DataTable
          columns={columns}
          rows={rows}
          onRowClick={viewStudent}
          maxHeight={420}
        />
        <Pager text={uiT("Hiển thị {0} / {1} học viên", undefined, { "0": rows.length, "1": classInfo.size })} pages={Math.ceil(classInfo.size / Math.max(roster.length, 1))} />
      </Card>

      {confirmingCancel && (
        <ConfirmDialog
          title={uiT("Hủy lớp học {0}?", undefined, { "0": classInfo.name })}
          notice={{
            title: "Bảo toàn dữ liệu lịch sử",
            text: "Hệ thống chuyển trạng thái lớp sang Đã hủy (không xóa cứng) và hủy các buổi học dự kiến để giữ nhật ký kiểm toán.",
          }}
          confirmLabel={cancelling ? uiT("Đang xử lý…") : uiT("Xác nhận hủy lớp")}
          confirmIcon={Trash2}
          onConfirm={handleCancelClass}
          onClose={() => !cancelling && setConfirmingCancel(false)}
        >
          {uiT("Bạn có chắc chắn muốn hủy lớp chưa có học viên ghi danh này không?")}
        </ConfirmDialog>
      )}
      {deleteTarget && (
        <DeleteClassDialog
          classItem={deleteTarget}
          onClose={() => setDeleteTarget(null)}
          onDeleted={() => navigate(`/khoahoc/${course.id}`, { replace: true })}
        />
      )}
    </div>
  )
}
