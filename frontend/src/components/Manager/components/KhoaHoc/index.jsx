import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  BookOpen,
  Calendar,
  Clock,
  GraduationCap,
  Hash,
  Layers,
  Pencil,
  Plus,
  Save,
  Settings2,
  Wallet,
} from 'lucide-react'
import {
  Btn,
  Card,
  CardHead,
  Chip,
  DataTable,
  Dialog,
  Notice,
  Pills,
  SearchBox,
  SelectField,
  TextAreaField,
  TextField,
} from '../../../../common/ui'
import { norm, vnd } from '../../../../common/format'
import { useManager } from '../../layout/ManagerContext'
import { academicStore, apiError, loadAcademic, FILTERS, STATUS, matchStatus } from './data'
import { createCatalogCourse, createClass, updateCatalogCourse } from '../../../../api/courses'
import ClassFormModal from './ClassFormModal'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


export default function KhoaHoc() {
  const { t: uiT } = useUiLanguage()

  const navigate = useNavigate()
  const { notify } = useManager()
  const { classes, courses, catalog } = academicStore.use()
  const courseName = (id) => courses.find((item) => item.id === id)?.name
  useEffect(() => { loadAcademic().catch((error) => notify(apiError(error))) }, [])
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('all')
  const [creating, setCreating] = useState(false)
  const [showCatalog, setShowCatalog] = useState(false)
  const [editingCourse, setEditingCourse] = useState(null)

  const searchText = norm(query)
  const rows = classes.filter((classItem) => (
    matchStatus(filter, classItem.status) &&
    norm(`${classItem.name} ${classItem.room} ${classItem.teacher}`).includes(searchText)
  ))

  const create = async (values) => {
    try {
      await createClass(values)
      await loadAcademic()
      setCreating(false)
      notify(`Đã tạo lớp ${values.name}`)
    } catch (error) { notify(apiError(error)) }
  }

  const columns = [
    { key: 'name', label: 'Lớp học', width: '19%', render: (classItem) => <strong>{classItem.name}</strong> },
    { key: 'course', label: 'Khóa học', width: '16%', render: (classItem) => courseName(classItem.courseId) },
    { key: 'teacher', label: 'Giảng viên', width: '17%' },
    { key: 'room', label: 'Phòng', width: '8%' },
    { key: 'schedule', label: 'Lịch học', width: '17%', render: (classItem) => `${classItem.days} · ${classItem.listTime}` },
    { key: 'size', label: 'Sĩ số', width: '8%', render: (classItem) => <strong>{classItem.size}/{classItem.cap}</strong> },
    { key: 'status', label: 'Trạng thái', width: '15%', render: (classItem) => <Chip tone={STATUS[classItem.status].tone}>{uiT(STATUS[classItem.status].label)}</Chip> },
  ]

  const catalogColumns = [
    { key: 'courseCode', label: 'Mã khóa', width: '13%', render: (c) => <strong>{c.courseCode || `#${c.id}`}</strong> },
    { key: 'name', label: 'Tên khóa học', width: '26%', render: (c) => <strong>{c.name}</strong> },
    { key: 'groupName', label: 'Chương trình / Cấp độ', width: '21%', render: (c) => `${c.groupName || c.groupId?.toUpperCase() || '—'} · ${c.levelName || `Cấp ${c.curriculumLevel || 1}`}` },
    { key: 'schedule', label: 'Lịch chuẩn', width: '15%', render: (c) => `${c.sessionsPerWeek ?? 2} buổi/tuần · ${c.sessionMinutes ?? 90} phút` },
    { key: 'fee', label: 'Học phí niêm yết', width: '14%', render: (c) => <strong>{vnd(c.fee ?? 0)}</strong> },
    {
      key: 'actions',
      label: 'Thao tác',
      width: '11%',
      render: (c) => (
        <Btn size="sm" variant="soft" icon={Pencil} onClick={() => setEditingCourse(c)}>{uiT("Sửa")}</Btn>
      ),
    },
  ]

  return (
    <div className="u-page">
      <div className="u-grid u-grid--2">
        {courses.map((classItem) => (
          <button key={classItem.id} type="button" className="kh-course" style={{ '--accent': classItem.accent }} onClick={() => navigate(`/khoahoc/${classItem.id}`)}>
            <span className="u-stat__icon"><BookOpen size={16} /></span>
            <strong>{classItem.name}</strong>
            {classItem.desc && <small>{classItem.desc}</small>}
            <small>{classItem.classes}{' '}{uiT("lớp ·")}{' '}{classItem.students}{' '}{uiT("học viên")}</small>
          </button>
        ))}
      </div>

      <div className="u-toolbar">
        <SearchBox value={query} onChange={setQuery} placeholder={uiT("Tìm lớp học, phòng, giảng viên...")} />
        <Pills items={FILTERS} value={filter} onChange={setFilter} />
        <span className="u-grow" />
        <Btn variant="soft" icon={Settings2} onClick={() => setShowCatalog((v) => !v)}>
          {showCatalog ? uiT("Ẩn cấu hình khóa học") : uiT("Cấu hình khóa học & học phí")}
        </Btn>
        <Btn icon={Plus} onClick={() => setCreating(true)}>{uiT("Tạo lớp mới")}</Btn>
      </div>

      {showCatalog && (
        <Card>
          <CardHead
            title={uiT("Danh mục khóa học & Mức học phí niêm yết")}
            sub={uiT("Cập nhật tên khóa học, số buổi/tuần, thời lượng và mức học phí chuẩn theo từng cấp độ")}
          >
            <Btn size="sm" icon={Plus} onClick={() => setEditingCourse({ isNew: true })}>{uiT("Thêm khóa học")}</Btn>
          </CardHead>
          <DataTable
            columns={catalogColumns}
            rows={catalog.courses || []}
            rowKey="id"
            chevron={false}
            empty={uiT("Chưa có khóa học trong danh mục")}
          />
        </Card>
      )}

      <Card>
        <DataTable columns={columns} rows={rows} onRowClick={(classItem) => navigate(`/khoahoc/${classItem.courseId}/lop/${classItem.id}`)} empty={uiT("Không có lớp học phù hợp")} maxHeight={480} />
      </Card>

      {creating && <ClassFormModal onSubmit={create} onClose={() => setCreating(false)} />}

      {editingCourse && (
        <CourseConfigModal
          course={editingCourse}
          groups={catalog.groups || []}
          levels={catalog.levels || []}
          onClose={() => setEditingCourse(null)}
          onSaved={async () => {
            await loadAcademic()
            setEditingCourse(null)
            notify(editingCourse.isNew ? 'Đã thêm khóa học mới' : 'Đã cập nhật thông tin khóa học & học phí')
          }}
        />
      )}
    </div>
  )
}

function CourseConfigModal({ course, groups, levels, onClose, onSaved }) {
  const { t: uiT } = useUiLanguage()

  const isNew = Boolean(course?.isNew)
  const [form, setForm] = useState({
    course_code: isNew ? '' : (course.courseCode || ''),
    name: isNew ? '' : (course.name || ''),
    group_id: String(course.groupNumericId || groups[0]?.id || 1),
    level_id: String(course.levelId || levels[0]?.id || 1),
    curriculum_level: String(course.curriculumLevel || 1),
    sessions_per_week: String(course.sessionsPerWeek || 2),
    session_minutes: String(course.sessionMinutes || 90),
    monthly_fee: String(course.fee ?? 0),
    description: isNew ? '' : (course.description || ''),
  })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function submit(e) {
    e.preventDefault()
    setError('')
    if (!form.course_code.trim() || !form.name.trim()) {
      setError('Vui lòng nhập đầy đủ mã khóa học và tên khóa học.')
      return
    }
    setSaving(true)
    try {
      const payload = {
        course_code: form.course_code.trim().toUpperCase(),
        name: form.name.trim(),
        group_id: Number(form.group_id),
        level_id: Number(form.level_id),
        curriculum_level: Number(form.curriculum_level) || 1,
        sessions_per_week: Number(form.sessions_per_week),
        session_minutes: Number(form.session_minutes),
        monthly_fee: Math.max(0, Math.round(Number(form.monthly_fee))),
        description: form.description.trim(),
      }
      if (isNew) {
        await createCatalogCourse(payload)
      } else {
        await updateCatalogCourse(course.id, payload)
      }
      await onSaved()
    } catch (err) {
      setError(apiError(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog
      title={isNew ? uiT("Thêm khóa học mới") : uiT("Chỉnh sửa khóa học — {0}", undefined, { "0": course.name })}
      subtitle={uiT("Cấu hình thông tin khóa học, thời lượng buổi học và mức học phí niêm yết")}
      onClose={onClose}
      size="md"
    >
      <form onSubmit={submit} noValidate>
        <div className="u-form">
          <TextField
            label={uiT("Mã khóa học")}
            icon={Hash}
            required
            maxLength={20}
            placeholder="VD: KID1"
            value={form.course_code}
            onChange={(e) => setForm({ ...form, course_code: e.target.value })}
          />
          <TextField
            label={uiT("Tên khóa học")}
            icon={BookOpen}
            required
            maxLength={150}
            placeholder={uiT("VD: Tiếng Anh Kid 1")}
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
          <SelectField
            label={uiT("Nhóm chương trình")}
            icon={Layers}
            required
            value={form.group_id}
            onChange={(e) => setForm({ ...form, group_id: e.target.value })}
            options={groups.map((g) => ({ value: String(g.id), label: `${g.name} (${g.code})` }))}
          />
          <SelectField
            label={uiT("Cấp độ đào tạo")}
            icon={GraduationCap}
            required
            value={form.level_id}
            onChange={(e) => setForm({ ...form, level_id: e.target.value })}
            options={levels.map((lv) => ({ value: String(lv.id), label: `${lv.name} (${lv.code})` }))}
          />
          <TextField
            label={uiT("Số buổi / tuần")}
            icon={Calendar}
            type="number"
            min={1}
            max={7}
            required
            value={form.sessions_per_week}
            onChange={(e) => setForm({ ...form, sessions_per_week: e.target.value })}
          />
          <TextField
            label={uiT("Thời lượng mỗi buổi (phút)")}
            icon={Clock}
            type="number"
            min={30}
            max={240}
            required
            value={form.session_minutes}
            onChange={(e) => setForm({ ...form, session_minutes: e.target.value })}
          />
          <TextField
            label={uiT("Học phí niêm yết (VNĐ)")}
            icon={Wallet}
            type="number"
            min={0}
            step={50000}
            required
            value={form.monthly_fee}
            onChange={(e) => setForm({ ...form, monthly_fee: e.target.value })}
          />
          <TextField
            label={uiT("Bậc chương trình (1–99)")}
            icon={Layers}
            type="number"
            min={1}
            max={99}
            required
            value={form.curriculum_level}
            onChange={(e) => setForm({ ...form, curriculum_level: e.target.value })}
          />
          <TextAreaField
            label={uiT("Mô tả khóa học")}
            full
            rows={2}
            maxLength={1000}
            placeholder={uiT("Mục tiêu đầu ra, giáo trình và đối tượng phù hợp...")}
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
          />
        </div>

        {error && (
          <div style={{ marginTop: 12 }}>
            <Notice tone="red" title={uiT("Chưa thể lưu cấu hình")}>
              <p role="alert" style={{ margin: 0 }}>{uiT(error)}</p>
            </Notice>
          </div>
        )}

        <div className="u-modal__foot">
          <Btn variant="muted" size="sq" onClick={onClose}>{uiT("Hủy")}</Btn>
          <Btn type="submit" size="sq" icon={Save} disabled={saving}>
            {saving ? uiT("Đang lưu...") : uiT("Lưu cấu hình")}
          </Btn>
        </div>
      </form>
    </Dialog>
  )
}
