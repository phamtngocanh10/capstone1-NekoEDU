import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { BackLink, Btn, Card, Chip, DataTable, MiniStat, Pager } from '../../../../common/ui'
import { usePageHeader, useManager } from '../../layout/ManagerContext'
import { PROGRESS_STATE, STATE } from './data'
import { useLanguage } from '../../../../i18n/LanguageContext'
import { getGradeWindows, saveGradeWindow, remindGrades } from '../../../../api/grades'
import { DangTai, useDuLieu } from '../../../Lecturer/components/dungchung/dungchung'
import ThietLapModal from './ThietLapModal'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


// Figma 13.1 — Điểm số của một khóa học, theo từng lớp
export default function DiemKhoaHoc() {
  const { t: uiT } = useUiLanguage()

  const { t } = useLanguage()
  const { courseId } = useParams()
  const navigate = useNavigate()
  const { notify } = useManager()
  usePageHeader(uiT("Điểm số khóa học"), uiT("Tiến độ nhập điểm giữa kỳ theo từng lớp"))
  const remote = useDuLieu(getGradeWindows)
  const course = remote.data?.find((item) => item.id === courseId)
  const rows = course?.rows ?? []
  const [setupOpen, setSetupOpen] = useState(false)
  const unfinishedCount = rows.filter((classItem) => classItem.state !== 'published').length

  async function saveSettings(values) {
    try {
      const { id, ...settings } = values
      remote.setData(await saveGradeWindow(id, settings))
      setSetupOpen(false)
      notify('Đã lưu thiết lập thời gian điểm số')
    } catch (error) { notify(error.message) }
  }

  async function remind(classId) {
    try { const result = await remindGrades({ courseId, classId }); notify(`Đã gửi ${result.sent} thông báo nhắc nhập điểm`) }
    catch (error) { notify(error.message) }
  }

  if (!course) return <DangTai error={uiT(remote.error || (remote.data ? 'Không tìm thấy khóa học' : ''))} retry={remote.reload} />

  const columns = [
    { key: 'name', label: 'Lớp học', width: '20%', render: (classItem) => <strong>{classItem.name}</strong> },
    { key: 'teacher', label: 'Giảng viên', width: '17%' },
    { key: 'students', label: 'Học viên', width: '10%' },
    { key: 'state', label: 'Trạng thái', width: '17%', render: (classItem) => <Chip tone={PROGRESS_STATE[classItem.state].tone}>{uiT(PROGRESS_STATE[classItem.state].label)}</Chip> },
    { key: 'at', label: 'Xác nhận lúc', width: '14%' },
    { key: 'avg', label: 'Điểm TB', width: '9%', render: (classItem) => <strong>{classItem.sourceAverage ?? classItem.avg}</strong> },
    {
      key: 'act', label: '', width: '10%',
      render: (classItem) => classItem.state !== 'published' && (
        <span onClick={(event) => event.stopPropagation()}>
          <Btn
            variant="ghost"
            size="sm"
            onClick={() => remind(classItem.id)}
          >{uiT("Nhắc")}</Btn>
        </span>
      ),
    },
  ]

  return (
    <div className="u-page">
      <BackLink to="/diemdanh">{uiT("Điểm số")}</BackLink>
      <Card className="ds-head">
        <div className="u-grow">
          <h2>{course.name}</h2>
          <Chip tone={STATE[course.state].tone}>{course.state === 'closed' ? t('grading.closed') : uiT(STATE[course.state].label)}</Chip>
          <p>{course.term}{' '}{uiT("· Giảng viên nhập điểm:")}{' '}{course.window}{' '}{uiT("· Công bố:")}{' '}{course.release.charAt(0).toLowerCase() + course.release.slice(1)}</p>
          <p className="ds-em ds-em--amber">{course.note}</p>
        </div>
        <Btn variant="soft" onClick={() => setSetupOpen(true)}>{uiT("Thiết lập thời gian")}</Btn>
        <Btn disabled={unfinishedCount === 0} onClick={() => remind()}>{uiT("Nhắc giảng viên chưa xong (")}{unfinishedCount}{' '}{uiT("lớp)")}</Btn>
      </Card>
      <div className="u-grid u-grid--3">
        <MiniStat label={uiT("Đã công bố")} value={uiT("{0} / {1} lớp", undefined, { "0": course.published, "1": course.total })} lg />
        <MiniStat label={uiT("Điểm trung bình khóa")} value={course.sourceAverage ?? course.avg} lg />
        <MiniStat label={uiT("Thời gian còn lại")} value={course.left} lg />
      </div>
      <Card>
        <DataTable columns={columns} rows={rows} onRowClick={(classItem) => navigate(`/diemdanh/lop/${classItem.id}?test=${encodeURIComponent(classItem.test)}`)} />
        <Pager text={uiT("Hiển thị {0} / {1} lớp · Nhấn vào lớp để xem bảng điểm", undefined, { "0": rows.length, "1": course.total })} pages={rows.length ? Math.ceil(course.total / rows.length) : 0} />
      </Card>
      {setupOpen && (
        <ThietLapModal course={course} courses={remote.data} onClose={() => setSetupOpen(false)} onSubmit={saveSettings} />
      )}
    </div>
  )
}
