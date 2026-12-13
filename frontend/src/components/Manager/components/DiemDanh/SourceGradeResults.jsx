import { Btn, Card, CardHead, DataTable } from '../../../../common/ui'
import { formatSnapshotDate } from '../../../../common/DataSourceNotice'
import { xuatExcel } from '../../../Lecturer/components/lophoc/taidanhsach'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


const dateLabel = (value) => value ? formatSnapshotDate(String(value).slice(0, 10)) : '—'
const scoreLabel = (value) => value == null || value === '' ? '—' : String(value)

export const SOURCE_GRADE_COLUMNS = [
  { key: 'student_name', label: 'Học viên', width: '20%', render: (row) => <div><strong>{row.student_name}</strong><small style={{ display: 'block' }}>{row.student_code}</small></div> },
  { key: 'assessment_name', label: 'Đợt kiểm tra', width: '19%' },
  { key: 'skill', label: 'Kỹ năng', width: '12%' },
  { key: 'score', label: 'Điểm đạt', width: '10%', render: (row) => <strong>{scoreLabel(row.score)} / {scoreLabel(row.score_max)}</strong> },
  { key: 'test_date', label: 'Ngày kiểm tra', width: '12%', render: (row) => dateLabel(row.test_date) },
  { key: 'published_at', label: 'Ngày công bố', width: '12%', render: (row) => dateLabel(row.published_at) },
  { key: 'comment', label: 'Nhận xét', width: '15%', render: (row) => row.comment || '—' },
]

export default function SourceGradeResults({ items, className, notify }) {
  const { t: uiT } = useUiLanguage()

  if (!items?.length) return null
  async function exportSource() {
    try {
      await xuatExcel(`Bang-diem-${className}`, ['Mã HV', 'Học viên', 'Đợt kiểm tra', 'Kỹ năng', 'Điểm đạt', 'Điểm tối đa', 'Ngày kiểm tra', 'Ngày công bố', 'Nhận xét'],
        items.map((row) => [row.student_code, row.student_name, row.assessment_name, row.skill, row.score, row.score_max, row.test_date, row.published_at, row.comment]))
      notify?.('Đã xuất bảng điểm')
    } catch (error) { notify?.(error.message) }
  }
  return (
    <Card>
      <CardHead title={uiT("Kết quả đánh giá · {0}", undefined, { "0": className })}>
        <Btn variant="ghost" size="sm" onClick={exportSource}>{uiT("Xuất bảng điểm")}</Btn>
      </CardHead>
      <DataTable columns={SOURCE_GRADE_COLUMNS} rows={items} rowKey="id" chevron={false} maxHeight={480} />
    </Card>
  )
}
