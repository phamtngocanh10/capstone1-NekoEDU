import { useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Download, Pencil, Plus, Trash2, Upload, UserCheck, CirclePlus, TrendingUp } from 'lucide-react'
import { Avatar, Btn, Card, Chip, ConfirmDialog, DataTable, Pager, Pills, SearchBox, StatCard } from '../../../../common/ui'
import { norm } from '../../../../common/format'
import { getManagedStudents, saveManagedStudent, deleteStudent, importStudents } from '../../../../api/students'
import { academicStore, apiError, loadAcademic } from '../KhoaHoc/data'
import { useManager } from '../../layout/ManagerContext'
import { FILTERS } from './data'
import StudentFormModal from './StudentFormModal'
import ExportModal from './ExportModal'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


export default function HocVien() {
  const { t: uiT } = useUiLanguage()

  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const { notify } = useManager()
  const fileRef = useRef(null)
  const [students, setStudents] = useState([])
  const { catalog } = academicStore.use()
  const reload = async () => setStudents(await getManagedStudents())
  const [saving, setSaving] = useState(false)
  const [query, setQuery] = useState(() => searchParams.get('q') ?? '')
  const [filter, setFilter] = useState('all')
  const [page, setPage] = useState(1)
  const PAGE_SIZE = 30
  const [modal, setModal] = useState(null) // { type: 'add' | 'edit' | 'delete' | 'export', student? }

  useEffect(() => {
    setQuery(searchParams.get('q') ?? '')
  }, [searchParams])

  useEffect(() => {
    let active = true
    getManagedStudents().then((items) => { if (active) setStudents(items) }).catch((error) => notify(apiError(error)))
    loadAcademic().catch((error) => notify(apiError(error)))
    return () => { active = false }
  }, [])

  const searchText = norm(query)
  const rows = students.filter((student) => {
    let matchesFilter = student.status === filter
    if (filter === 'all') matchesFilter = true
    if (filter === 'overdue') matchesFilter = student.tuition === 'overdue'
    return matchesFilter && norm(`${student.name} ${student.studentCode ?? student.id} ${student.className ?? ''} ${student.parentPhone}`).includes(searchText)
  })
  useEffect(() => { setPage(1) }, [query, filter])
  const totalPages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE))
  const safePage = Math.min(page, totalPages)
  const pagedRows = rows.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)

  const closeModal = () => setModal(null)
  const saveStudent = async (values) => {
    if (saving) return
    setSaving(true)
    try {
      const saved = await saveManagedStudent(values, modal.type === 'edit' ? modal.student.backendId : undefined)
      await reload()
      closeModal()
      notify(saved.guardianStudents > 1 ? `Đã lưu hồ sơ. Thông tin phụ huynh dùng chung cho ${saved.guardianStudents} học viên.` : saved.enrollmentState === 'pending' ? 'Đã lưu hồ sơ. Học viên chưa xếp lớp.' : 'Đã lưu hồ sơ và ghi danh học viên')
    } catch (error) { notify(apiError(error)) }
    finally { setSaving(false) }
  }
  const removeStudent = async () => {
    try {
      await deleteStudent(modal.student.backendId)
      await reload()
      closeModal()
      notify('Đã ngừng học hồ sơ; lịch sử được giữ nguyên')
    } catch (error) { notify(apiError(error)) }
  }

  async function handleFileChange(event) {
    const file = event.target.files?.[0]
    if (!file) return
    try {
      const result = await importStudents(file)
      await reload()
      notify(`Đã nhập ${result.count} học viên`)
    } catch (error) { notify(apiError(error)) }
    event.target.value = ''
  }

  function handleExportDone(fileName) {
    notify(`Đã tạo file ${fileName}`)
    closeModal()
  }

  const columns = [
    {
      key: 'name', label: 'Học viên', width: '23%',
      render: (student) => (
        <div className="u-person">
          <Avatar name={student.name} tone="soft" />
          <div><strong>{student.name}</strong><small>{student.studentCode ?? student.id}</small></div>
        </div>
      ),
    },
    { key: 'className', label: 'Lớp đang học', width: '18%' },
    { key: 'joined', label: 'Ngày nhập học', width: '15%' },
    {
      key: 'tuition', label: 'Học phí', width: '15%',
      render: (student) => student.tuition === 'pending'
        ? <span>{uiT("Chưa thanh toán")}</span>
        : <Chip tone={student.tuition === 'paid' ? 'green' : 'red'}>{student.tuition === 'paid' ? uiT("Đã thanh toán") : uiT("Quá hạn")}</Chip>,
    },
    { key: 'status', label: 'Trạng thái', width: '10%', render: (student) => <strong>{uiT(student.statusLabel ?? (student.status === 'studying' ? 'Đang học' : 'Ngừng học'))}</strong> },
    {
      key: 'actions', label: 'Thao tác', width: '19%',
      render: (student) => (
        <div className="hv-actions" onClick={(e) => e.stopPropagation()}>
          <Btn variant="soft" size="sm" icon={Pencil} onClick={() => setModal({ type: 'edit', student: student })}>{uiT("Sửa")}</Btn>
          <Btn variant="danger-soft" size="sm" icon={Trash2} onClick={() => setModal({ type: 'delete', student: student })}>{uiT("Xóa")}</Btn>
        </div>
      ),
    },
  ]

  return (
    <div className="u-page">
      <div className="u-grid u-grid--2">
        <StatCard icon={UserCheck} label={uiT("Tổng học viên")} value={String(students.length)} />
        <StatCard icon={CirclePlus} tone="green" accent="green" label={uiT("Tuyển sinh mới (tháng {0})", undefined, { "0": new Date().getMonth() + 1 })} value={students.filter((item) => item.enrolledAt?.slice(0, 7) === new Date().toISOString().slice(0, 7)).length} deltaIcon={TrendingUp} />
      </div>

      <div className="u-toolbar">
        <SearchBox value={query} onChange={setQuery} placeholder={uiT("Tìm theo tên, mã học viên, SĐT...")} />
        <Pills items={FILTERS} value={filter} onChange={setFilter} />
        <span className="u-grow" />
        <Btn variant="icon" aria-label={uiT("Xuất danh sách")} onClick={() => setModal({ type: 'export' })} icon={Download} />
        <Btn variant="icon" aria-label={uiT("Nhập danh sách từ file")} onClick={() => fileRef.current?.click()} icon={Upload} />
        <input ref={fileRef} type="file" accept=".xlsx,.csv" hidden onChange={handleFileChange} />
        <Btn icon={Plus} onClick={() => setModal({ type: 'add' })}>{uiT("Thêm học viên")}</Btn>
      </div>

      <Card>
        <DataTable
          columns={columns}
          rows={pagedRows}
          onRowClick={(student) => navigate(`/hocvien/${student.id}`, { state: { backTo: '/hocvien', backLabel: 'Học viên' } })}
          empty={uiT("Không có học viên phù hợp")}
        />
        <Pager
          text={rows.length
            ? uiT("Hiển thị {0}–{1} / {2} học viên", undefined, { "0": (safePage - 1) * PAGE_SIZE + 1, "1": Math.min(safePage * PAGE_SIZE, rows.length), "2": rows.length })
            : uiT("Không có học viên phù hợp")}
          pages={totalPages}
          page={safePage}
          onPage={setPage}
        />
      </Card>

      {(modal?.type === 'add' || modal?.type === 'edit') && (
        <StudentFormModal
          student={modal.student}
          catalog={catalog}
          onSubmit={saveStudent}
          onClose={closeModal}
        />
      )}
      {modal?.type === 'delete' && (
        <ConfirmDialog
          title={uiT("Xóa hồ sơ học viên?")}
          confirmLabel={uiT("Ngừng học")}
          confirmIcon={Trash2}
          notice={{ title: 'Lưu trữ hồ sơ', text: 'Học viên ngừng học; điểm danh, điểm số và lịch sử học phí được giữ nguyên.' }}
          onConfirm={removeStudent}
          onClose={closeModal}
        >{uiT("Bạn sắp ngừng học hồ sơ của")}{' '}<b>{modal.student.name} ({modal.student.id})</b>.
        </ConfirmDialog>
      )}
      {modal?.type === 'export' && (
        <ExportModal students={students} total={students.length} onClose={closeModal} onDone={handleExportDone} />
      )}
    </div>
  )
}
