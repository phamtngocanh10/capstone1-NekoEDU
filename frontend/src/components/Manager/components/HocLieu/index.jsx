import { useCallback, useEffect, useMemo, useState } from 'react'
import { Download, FileText, Pencil, Plus, Save, Trash2, Upload } from 'lucide-react'
import {
  Btn,
  Card,
  CardHead,
  CheckRow,
  Chip,
  ConfirmDialog,
  DataTable,
  Dialog,
  DropZone,
  Notice,
  SearchBox,
  SelectField,
  TextField,
} from '../../../../common/ui'
import { norm } from '../../../../common/format'
import { useManager } from '../../layout/ManagerContext'
import { apiGiangVien } from '../../../../api/giangvien'
import { operationError } from '../../../../api/finance'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


const ACCEPTED = ['pdf', 'docx', 'pptx', 'mp3']
const MAX_FILE_SIZE = 20 * 1024 * 1024

function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export default function HocLieu() {
  const { t: uiT } = useUiLanguage()

  const { notify } = useManager()
  const [documents, setDocuments] = useState([])
  const [classes, setClasses] = useState([])
  const [loading, setLoading] = useState(true)
  const [query, setQuery] = useState('')
  const [classFilter, setClassFilter] = useState('all')
  const [uploadOpen, setUploadOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [deleting, setDeleting] = useState(null)
  const [busyId, setBusyId] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [docs, cls] = await Promise.all([
        apiGiangVien.documents(),
        apiGiangVien.classes(),
      ])
      setDocuments(Array.isArray(docs) ? docs : [])
      setClasses(Array.isArray(cls) ? cls : [])
    } catch (err) {
      notify(operationError(err))
    } finally {
      setLoading(false)
    }
  }, [notify])

  useEffect(() => { load() }, [load])

  const classMap = useMemo(() => {
    const map = {}
    for (const c of classes) map[String(c.id)] = c.name
    return map
  }, [classes])

  const rows = useMemo(() => {
    const q = norm(query)
    return documents.filter((doc) => {
      const matchesClass = classFilter === 'all' || (doc.classIds || []).includes(classFilter)
      const clsNames = (doc.classIds || []).map((cid) => classMap[String(cid)] || '').join(' ')
      const matchesQuery = !q || norm(`${doc.name} ${clsNames}`).includes(q)
      return matchesClass && matchesQuery
    })
  }, [documents, classFilter, query, classMap])

  async function handleDownload(doc) {
    setBusyId(doc.id)
    try {
      const blob = await apiGiangVien.downloadDocument(doc.id)
      saveBlob(blob, doc.name)
      load()
    } catch (err) {
      notify(operationError(err))
    } finally {
      setBusyId(null)
    }
  }

  async function confirmDelete() {
    if (!deleting) return
    const doc = deleting
    setBusyId(doc.id)
    try {
      await apiGiangVien.deleteDocument(doc.id)
      setDeleting(null)
      notify('Đã xóa học liệu')
      load()
    } catch (err) {
      notify(operationError(err))
    } finally {
      setBusyId(null)
    }
  }

  const columns = [
    {
      key: 'name',
      label: 'Tên học liệu',
      width: '30%',
      render: (r) => (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <FileText size={16} style={{ flexShrink: 0, color: 'var(--primary)' }} />
          <strong>{r.name}</strong>
        </div>
      ),
    },
    {
      key: 'classes',
      label: 'Lớp áp dụng',
      width: '28%',
      render: (r) => (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
          {(r.classIds || []).map((cid) => (
            <Chip key={cid} tone="blue">{classMap[String(cid)] || uiT("Lớp #{0}", undefined, { "0": cid })}</Chip>
          ))}
        </div>
      ),
    },
    { key: 'size', label: 'Dung lượng', width: '10%' },
    { key: 'downloads', label: 'Lượt tải', width: '9%', render: (r) => <strong>{r.downloads ?? 0}</strong> },
    {
      key: 'date',
      label: 'Ngày tải lên',
      width: '11%',
      render: (r) => (r.date ? r.date.split('-').reverse().join('/') : '—'),
    },
    {
      key: 'actions',
      label: 'Thao tác',
      width: '12%',
      render: (r) => (
        <div style={{ display: 'flex', gap: 6 }}>
          <Btn size="sm" variant="soft" icon={Download} disabled={busyId === r.id} onClick={() => handleDownload(r)} aria-label={uiT("Tải xuống")} />
          <Btn size="sm" variant="soft" icon={Pencil} disabled={busyId === r.id} onClick={() => setEditing(r)} aria-label={uiT("Sửa học liệu")} />
          <Btn size="sm" variant="outline-danger" icon={Trash2} disabled={busyId === r.id} onClick={() => setDeleting(r)} aria-label={uiT("Xóa học liệu")} />
        </div>
      ),
    },
  ]

  return (
    <div className="u-page">
      <div className="u-toolbar">
        <SearchBox value={query} onChange={setQuery} placeholder={uiT("Tìm theo tên học liệu hoặc tên lớp...")} />
        <div style={{ minWidth: 210 }}>
          <SelectField
            small
            aria-label={uiT("Lọc theo lớp học")}
            value={classFilter}
            onChange={(e) => setClassFilter(e.target.value)}
            options={[
              { value: 'all', label: `Tất cả lớp học (${classes.length})` },
              ...classes.map((c) => ({ value: String(c.id), label: c.name, translate: false })),
            ]}
          />
        </div>
        <span className="u-grow" />
        <Btn icon={Plus} onClick={() => setUploadOpen(true)}>{uiT("Tải lên học liệu")}</Btn>
      </div>

      <Card>
        <CardHead
          title={uiT("Kho học liệu & Bài giảng toàn trung tâm")}
          sub={uiT("Quản lý, phân phối bài giảng PDF, DOCX, PPTX, MP3 đến các lớp học và học viên")}
        />
        <DataTable
          columns={columns}
          rows={rows}
          rowKey="id"
          chevron={false}
          empty={loading ? uiT("Đang tải danh sách học liệu...") : uiT("Chưa có học liệu phù hợp. Bấm \"Tải lên học liệu\" để thêm mới.")}
        />
      </Card>

      {uploadOpen && (
        <UploadMaterialModal
          classes={classes}
          onClose={() => setUploadOpen(false)}
          onDone={() => {
            setUploadOpen(false)
            notify('Đã tải lên và chia sẻ học liệu')
            load()
          }}
        />
      )}

      {editing && (
        <EditMaterialModal
          doc={editing}
          classes={classes}
          onClose={() => setEditing(null)}
          onDone={() => {
            setEditing(null)
            notify('Đã cập nhật học liệu')
            load()
          }}
        />
      )}

      {deleting && (
        <ConfirmDialog
          title={uiT("Gỡ học liệu khỏi các lớp?")}
          confirmLabel={busyId === deleting.id ? uiT("Đang xóa…") : uiT("Gỡ học liệu")}
          confirmIcon={Trash2}
          onConfirm={confirmDelete}
          onClose={() => { if (busyId !== deleting.id) setDeleting(null) }}
        >{uiT("Học liệu")}{' '}<strong>{deleting.name}</strong>{' '}{uiT("sẽ bị gỡ khỏi toàn bộ lớp học đang chia sẻ và học viên không thể tải xuống nữa.")}</ConfirmDialog>
      )}
    </div>
  )
}

function ClassCheckGrid({ classes, selectedIds, onToggle }) {
  const { t: uiT } = useUiLanguage()

  return (
    <div className="u-field u-field--full">
      <span className="u-field__label">{uiT("Áp dụng cho lớp (")}{selectedIds.length}{' '}{uiT("lớp đã chọn)")}<b> *</b>
      </span>
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
          gap: '8px 14px',
          maxHeight: 168,
          overflowY: 'auto',
          padding: '12px 14px',
          borderRadius: 10,
          border: '1px solid var(--border)',
          background: 'var(--surface-raised)',
        }}
      >
        {classes.map((c) => (
          <CheckRow
            key={c.id}
            checked={selectedIds.includes(String(c.id))}
            onChange={() => onToggle(String(c.id))}
          >
            {c.name}
          </CheckRow>
        ))}
      </div>
    </div>
  )
}

function UploadMaterialModal({ classes, onClose, onDone }) {
  const { t: uiT } = useUiLanguage()

  const [selectedIds, setSelectedIds] = useState(classes[0] ? [String(classes[0].id)] : [])
  const [name, setName] = useState('')
  const [file, setFile] = useState(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  function pickFile(files) {
    const nextFile = files?.[0]
    setError('')
    if (!nextFile) return
    const ext = nextFile.name.split('.').at(-1).toLowerCase()
    if (!ACCEPTED.includes(ext) || !nextFile.size || nextFile.size > MAX_FILE_SIZE) {
      setError('Chỉ hỗ trợ PDF, DOCX, PPTX, MP3 với dung lượng tối đa 20 MB.')
      setFile(null)
      return
    }
    setFile(nextFile)
    setName(nextFile.name)
  }

  function toggleClass(cid) {
    setSelectedIds((prev) => (prev.includes(cid) ? prev.filter((id) => id !== cid) : [...prev, cid]))
  }

  async function submit(e) {
    e.preventDefault()
    setError('')
    if (!file || !name.trim()) {
      setError('Vui lòng chọn tệp và nhập tên hiển thị học liệu.')
      return
    }
    if (!selectedIds.length) {
      setError('Vui lòng chọn ít nhất một lớp áp dụng.')
      return
    }
    setSaving(true)
    try {
      const ext = file.name.split('.').at(-1).toLowerCase()
      let displayName = name.trim()
      if (!displayName.toLowerCase().endsWith(`.${ext}`)) displayName += `.${ext}`
      await apiGiangVien.uploadDocument(file, { name: displayName, classIds: selectedIds })
      onDone()
    } catch (err) {
      setError(operationError(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog
      title={uiT("Tải lên học liệu mới")}
      subtitle={uiT("Chia sẻ bài giảng, đề ôn tập hoặc tệp nghe cho một hay nhiều lớp")}
      onClose={onClose}
      size="md"
    >
      <form onSubmit={submit} noValidate>
        <div className="u-form">
          <TextField
            label={uiT("Tên hiển thị học liệu")}
            icon={FileText}
            required
            full
            maxLength={200}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder={uiT("VD: Bài giảng Unit 5 - Listening.pdf")}
          />
          <div className="u-field u-field--full">
            <span className="u-field__label">{uiT("Tệp bài giảng")}<b> *</b></span>
            <DropZone
              light
              accept=".pdf,.docx,.pptx,.mp3"
              title={file ? uiT("Đã chọn: {0}", undefined, { "0": file.name }) : uiT("Kéo thả tệp vào đây hoặc bấm để chọn")}
              hint={uiT("Hỗ trợ PDF, DOCX, PPTX, MP3 · Dung lượng tối đa 20 MB")}
              onFiles={pickFile}
            />
          </div>
          <ClassCheckGrid classes={classes} selectedIds={selectedIds} onToggle={toggleClass} />
        </div>

        {error && (
          <div style={{ marginTop: 12 }}>
            <Notice tone="red" title={uiT("Chưa thể tải lên học liệu")}>
              <p role="alert" style={{ margin: 0 }}>{uiT(error)}</p>
            </Notice>
          </div>
        )}

        <div className="u-modal__foot">
          <Btn variant="muted" size="sq" onClick={onClose}>{uiT("Hủy")}</Btn>
          <Btn type="submit" size="sq" icon={Upload} disabled={saving || !file}>
            {saving ? uiT("Đang tải lên...") : uiT("Tải lên & Chia sẻ")}
          </Btn>
        </div>
      </form>
    </Dialog>
  )
}

function EditMaterialModal({ doc, classes, onClose, onDone }) {
  const { t: uiT } = useUiLanguage()

  const [name, setName] = useState(doc.name || '')
  const [selectedIds, setSelectedIds] = useState(doc.classIds || [])
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  function toggleClass(cid) {
    setSelectedIds((prev) => (prev.includes(cid) ? prev.filter((id) => id !== cid) : [...prev, cid]))
  }

  async function submit(e) {
    e.preventDefault()
    setError('')
    if (!name.trim()) {
      setError('Tên học liệu không được để trống.')
      return
    }
    if (!selectedIds.length) {
      setError('Học liệu phải áp dụng cho ít nhất một lớp.')
      return
    }
    setSaving(true)
    try {
      const ext = doc.name.split('.').at(-1)
      let displayName = name.trim()
      if (ext && !displayName.toLowerCase().endsWith(`.${ext.toLowerCase()}`)) displayName += `.${ext}`
      await apiGiangVien.updateDocument({ ...doc, name: displayName, classIds: selectedIds })
      onDone()
    } catch (err) {
      setError(operationError(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog
      title={uiT("Chỉnh sửa học liệu")}
      subtitle={uiT("Đổi tên hiển thị hoặc thay đổi danh sách lớp được chia sẻ")}
      onClose={onClose}
      size="md"
    >
      <form onSubmit={submit} noValidate>
        <div className="u-form">
          <TextField
            label={uiT("Tên hiển thị")}
            icon={FileText}
            required
            full
            maxLength={200}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <ClassCheckGrid classes={classes} selectedIds={selectedIds} onToggle={toggleClass} />
        </div>

        {error && (
          <div style={{ marginTop: 12 }}>
            <Notice tone="red" title={uiT("Chưa thể cập nhật")}>
              <p role="alert" style={{ margin: 0 }}>{uiT(error)}</p>
            </Notice>
          </div>
        )}

        <div className="u-modal__foot">
          <Btn variant="muted" size="sq" onClick={onClose}>{uiT("Hủy")}</Btn>
          <Btn type="submit" size="sq" icon={Save} disabled={saving}>
            {saving ? uiT("Đang lưu...") : uiT("Lưu thay đổi")}
          </Btn>
        </div>
      </form>
    </Dialog>
  )
}
