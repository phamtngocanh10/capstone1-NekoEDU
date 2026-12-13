import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Plus, Trash2 } from 'lucide-react'
import { BackLink, Btn, Card, Chip, ConfirmDialog, DataTable, MiniStat, Pager, Pills } from '../../../../common/ui'
import { usePageHeader, useManager } from '../../layout/ManagerContext'
import { academicStore, apiError, loadAcademic, FILTERS, STATUS, matchStatus } from './data'
import { createClass as persistClass, deactivateClass } from '../../../../api/courses'
import ClassFormModal from './ClassFormModal'
import DeleteClassDialog from './DeleteClassDialog'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


const LATEST = { done: ['green', 'Đã điểm danh'], todo: ['amber', 'Chưa điểm danh'] }

// Figma 10.1 — Danh sách lớp của một khóa học
export default function DanhSachLop() {
  const { t: uiT } = useUiLanguage()

  const { courseId } = useParams()
  const navigate = useNavigate()
  const { notify } = useManager()
  const { courses, classes } = academicStore.use()
  const course = courses.find((item) => item.id === courseId) ?? { id: courseId, name: '', classes: 0, students: 0, desc: '', open: 0, soon: 0, avgSize: '—' }
  useEffect(() => { loadAcademic().catch((error) => notify(apiError(error))) }, [courseId])
  usePageHeader(course.name, [uiT("{0} lớp", undefined, { "0": course.classes }), uiT("{0} học viên", undefined, { "0": course.students }), course.desc].filter(Boolean).join(' · '))
  const [filter, setFilter] = useState('all')
  const [creating, setCreating] = useState(false)
  const [cancelTarget, setCancelTarget] = useState(null)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [cancelling, setCancelling] = useState(false)
  const allClasses = classes.filter((item) => item.courseId === course.id)
  const rows = allClasses.filter((classItem) => matchStatus(filter, classItem.status))

  async function createClass(values) {
    try {
      await persistClass(values)
      await loadAcademic()
      setCreating(false)
      notify(`Đã tạo lớp ${values.name}`)
    } catch (error) { notify(apiError(error)) }
  }

  async function confirmCancelClass() {
    if (!cancelTarget || cancelling) return
    setCancelling(true)
    try {
      await deactivateClass(cancelTarget.backendId ?? cancelTarget.id)
      await loadAcademic()
      notify(uiT("Đã hủy lớp {0}", undefined, { "0": cancelTarget.name }))
      setCancelTarget(null)
    } catch (error) {
      setCancelTarget(null)
      notify(apiError(error))
    } finally {
      setCancelling(false)
    }
  }

  const columns = [
    { key: 'name', label: 'Lớp học', width: '18%', render: (classItem) => <strong>{classItem.name}</strong> },
    { key: 'teacher', label: 'Giảng viên', width: '15%' },
    { key: 'room', label: 'Phòng', width: '7%' },
    { key: 'schedule', label: 'Lịch học', width: '19%', render: (classItem) => `${classItem.days} · ${classItem.range}` },
    { key: 'size', label: 'Sĩ số', width: '7%', render: (classItem) => <strong>{classItem.size}/{classItem.cap}</strong> },
    {
      key: 'latest', label: 'Buổi gần nhất', width: '12%',
      render: (classItem) => (classItem.latest ? <Chip tone={LATEST[classItem.latest][0]}>{uiT(LATEST[classItem.latest][1])}</Chip> : '—'),
    },
    {
      key: 'status', label: 'Trạng thái', width: '12%',
      render: (classItem) => (
        <Chip tone={classItem.statusCode === 'CANCELLED' ? 'red' : STATUS[classItem.status].tone}>
          {classItem.statusCode === 'CANCELLED' ? uiT("Đã hủy") : uiT(STATUS[classItem.status].label)}
        </Chip>
      ),
    },
    {
      key: 'actions', label: 'Thao tác', width: '10%',
      render: (classItem) => {
        const isCancelled = classItem.statusCode === 'CANCELLED'
        if (isCancelled) return (
          <Btn
            variant="danger-soft" size="sm" icon={Trash2}
            onClick={(event) => { event.stopPropagation(); setDeleteTarget(classItem) }}
            onKeyDown={(event) => event.stopPropagation()}
          >
            {uiT("Xóa lớp")}
          </Btn>
        )
        const canCancel = classItem.statusCode !== 'COMPLETED' && Number(classItem.size || 0) === 0
        return (
          <div onClick={(event) => event.stopPropagation()}>
            <Btn
              variant="ghost"
              size="sm"
              icon={Trash2}
              disabled={!canCancel}
              title={canCancel ? uiT("Hủy lớp chưa có học viên ghi danh") : uiT("Chỉ hủy được lớp chưa có học viên ghi danh và chưa hoàn thành.")}
              onClick={() => setCancelTarget(classItem)}
            >
              {uiT("Hủy lớp")}
            </Btn>
          </div>
        )
      },
    },
  ]

  return (
    <div className="u-page">
      <BackLink to="/khoahoc">{uiT("Khóa học & Lớp học")}</BackLink>
      <div className="u-grid u-grid--4">
        <MiniStat label={uiT("Tổng số lớp")} value={course.classes} />
        <MiniStat label={uiT("Đang mở")} value={course.open} />
        <MiniStat label={uiT("Sắp khai giảng")} value={course.soon} />
        <MiniStat label={uiT("Sĩ số trung bình")} value={course.avgSize} />
      </div>
      <div className="u-toolbar">
        <Pills items={FILTERS} value={filter} onChange={setFilter} />
        <span className="u-grow" />
        <Btn icon={Plus} onClick={() => setCreating(true)}>{uiT("Tạo lớp mới")}</Btn>
      </div>
      <Card>
        <DataTable columns={columns} rows={rows} onRowClick={(classItem) => navigate(`/khoahoc/${course.id}/lop/${classItem.id}`)} maxHeight={480} />
        <Pager text={uiT("Hiển thị {0} / {1} lớp", undefined, { "0": rows.length, "1": course.classes })} pages={Math.ceil(course.classes / Math.max(allClasses.length, 1))} />
      </Card>
      {creating && <ClassFormModal course={course} onSubmit={createClass} onClose={() => setCreating(false)} />}
      {deleteTarget && (
        <DeleteClassDialog
          classItem={deleteTarget}
          onClose={() => setDeleteTarget(null)}
          onDeleted={() => setDeleteTarget(null)}
        />
      )}
      {cancelTarget && (
        <ConfirmDialog
          title={uiT("Hủy lớp học {0}?", undefined, { "0": cancelTarget.name })}
          notice={{
            title: "Bảo toàn dữ liệu lịch sử",
            text: "Hệ thống chuyển trạng thái lớp sang Đã hủy (không xóa cứng) và hủy các buổi học dự kiến để giữ nhật ký kiểm toán.",
          }}
          confirmLabel={cancelling ? uiT("Đang xử lý…") : uiT("Xác nhận hủy lớp")}
          confirmIcon={Trash2}
          onConfirm={confirmCancelClass}
          onClose={() => !cancelling && setCancelTarget(null)}
        >
          {uiT("Bạn có chắc chắn muốn hủy lớp chưa có học viên ghi danh này không?")}
        </ConfirmDialog>
      )}
    </div>
  )
}
