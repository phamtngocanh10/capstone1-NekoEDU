import { useParams, useSearchParams } from "react-router-dom";
import { useState } from 'react';
import {
  Avatar,
  BackLink,
  Btn,
  Card,
  Chip,
  DataTable,
  Pager,
} from "../../../../common/ui";
import { xuatExcel } from '../../../Lecturer/components/lophoc/taidanhsach';
import { usePageHeader, useManager } from "../../layout/ManagerContext";
import { avg, grade } from "./data";
import { apiGiangVien } from '../../../../api/giangvien';
import { getClassGrades, reopenClassGrades } from '../../../../api/grades';
import { DangTai, useDuLieu } from '../../../Lecturer/components/dungchung/dungchung';
import SourceGradeResults from './SourceGradeResults';
import { useLanguage as useUiLanguage, Translation as UiTranslation } from "../../../../i18n/LanguageContext";


const SKILL_NAMES = ["Nghe", "Đọc", "Nói", "Viết"];

const COLUMNS = [
  {
    key: "name",
    label: "Học viên",
    width: "28%",
    render: (student) => (
      <div className="u-person">
        <Avatar name={student.name} initial="first" tone="soft" />
        <div>
          <strong>{student.name}</strong>
          <small>{student.id}</small>
        </div>
      </div>
    ),
  },
  ...SKILL_NAMES.map((label, index) => ({
    key: label,
    label,
    width: "11%",
    render: (student) => student.scores[index] === '' ? '—' : Number(student.scores[index]).toFixed(1),
  })),
  {
    key: "averageScore",
    label: "Trung bình",
    width: "12%",
    render: (student) => (
      <strong style={{ color: "var(--primary-2)", fontSize: 13.5 }}>
        {student.averageScore === null ? '—' : student.averageScore.toFixed(1)}
      </strong>
    ),
  },
  {
    key: "grade",
    label: "Xếp loại",
    width: "12%",
    render: (student) => {
      const [label, tone] = grade(student.averageScore) ?? ['—', 'gray'];
      return <UiTranslation>{uiT => (<Chip tone={tone}>{uiT(label)}</Chip>)}</UiTranslation>;
    },
  },
];

export default function BangDiemLop() {
  const { t: uiT } = useUiLanguage()

  const { classId } = useParams();
  const [params] = useSearchParams();
  const test = params.get('test') || 'Kiểm tra giữa kỳ';
  const [showEntryBoard, setShowEntryBoard] = useState(false);
  const { notify } = useManager();
  usePageHeader(uiT("Bảng điểm lớp"), uiT("Điểm từng học viên của lớp"));

  const remote = useDuLieu(async () => ({ classes: await apiGiangVien.classes(), grade: await getClassGrades(classId, test) }), [classId, test]);
  const classInfo = remote.data?.classes.find(item => item.id === classId);
  const students = (remote.data?.grade.rows ?? []).map(student => ({
    id: student.studentId, name: student.name, scores: student.scores,
    averageScore: student.scores.every(score => score !== '') ? avg(student.scores) : null,
  }));
  const classAverage = avg(students.map((student) => student.averageScore));
  const source = remote.data?.grade.source_results;
  const hasSourceResults = Boolean(source?.items?.length);
  const hasEnteredScores = students.some((student) => student.scores.some((score) => score !== '' && score !== null));

  async function reopen() {
    try { await reopenClassGrades(classId, remote.data.grade.test); remote.reload(); notify('Đã mở lại nhập điểm cho giảng viên'); }
    catch (error) { notify(error.message); }
  }

  if (!remote.data || !classInfo) return <DangTai error={uiT(remote.error || (remote.data ? 'Không tìm thấy lớp học' : ''))} retry={remote.reload} />;

  async function exportCsv() {
    try {
      await xuatExcel(`Bang-diem-${classInfo.id}`, ["Mã HV", "Họ tên", ...SKILL_NAMES, "Trung bình"],
        students.map(student => [student.id, student.name, ...student.scores, student.averageScore]));
      notify('Đã xuất bảng điểm Excel');
    } catch (error) { notify(error.message); }
  }

  return (
    <div className="u-page">
      <BackLink to="/diemdanh">{uiT("Điểm số")}</BackLink>
      <SourceGradeResults items={source?.items} sourceFile={source?.source_file} dataAsOf={source?.data_as_of} className={classInfo.name} notify={notify} />
      {hasSourceResults && !hasEnteredScores && <Card>
        <p className="u-faint" style={{ marginBottom: 12 }}>{uiT("Bảng nhập 4 kỹ năng thang 0–10 dành cho bài kiểm tra mới.")}</p>
        <Btn variant="soft" onClick={() => setShowEntryBoard((value) => !value)}>{showEntryBoard ? uiT("Ẩn bảng nhập điểm mới") : uiT("Mở bảng nhập điểm mới")}</Btn>
      </Card>}
      {(!hasSourceResults || hasEnteredScores || showEntryBoard) && <>
      <Card className="ds-head">
        <div className="u-grow">
          <h2>{classInfo.name} · {uiT(remote.data.grade.test)}</h2>
          <Chip tone={remote.data.grade.status === 'published' ? 'green' : 'amber'}>{remote.data.grade.status === 'published' ? uiT("Đã công bố") : uiT("Chưa công bố")}</Chip>
          <p>
            {uiT('Giảng viên')} {classInfo.teacher} · {students.length}{' '}{uiT("học viên · Xác nhận")}{' '}{remote.data.grade.confirmedAt ? new Date(remote.data.grade.confirmedAt).toLocaleString('vi-VN') : '—'}{' '}{uiT("· Công bố")}{' '}{remote.data.grade.publishedAt ? new Date(remote.data.grade.publishedAt).toLocaleString('vi-VN') : '—'}
          </p>
          <p className="ds-em ds-em--blue">{uiT("Điểm trung bình lớp")}{' '}{classAverage === null ? '—' : classAverage.toFixed(1)} / {remote.data.grade.scoreMax ?? 10} · {uiT(remote.data.grade.test)}
          </p>
        </div>
        <Btn
          variant="soft"
          to={`/diemdanh/nhap-diem?lop=${encodeURIComponent(classInfo.name)}&test=${encodeURIComponent(test)}`}
        >{uiT("Nhập hộ điểm")}</Btn>
        <Btn
          variant="ghost"
          onClick={reopen}
        >{uiT("Mở lại cho giảng viên")}</Btn>
        <Btn variant="ghost" onClick={exportCsv}>{uiT("Xuất Excel")}</Btn>
      </Card>
      <Card>
        <DataTable columns={COLUMNS} rows={students} chevron={false} />
        <Pager
          text={uiT("Hiển thị {0} / {1} học viên · Điểm do giảng viên nhập và xác nhận; Manager chỉ đặt thời gian, nhập hộ khi cần", undefined, { "0": students.length, "1": students.length })}
          pages={1}
        />
      </Card>
      </>}
    </div>
  );
}
