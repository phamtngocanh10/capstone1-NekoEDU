import { useState } from 'react';
import { useParams } from 'react-router-dom';
import { BookOpen, Download, Users } from 'lucide-react';
import { BackLink, Btn, Card, Chip, MiniStat } from '../../../../common/ui/index';
import { useTieuDeTrang } from '../../layout/ngucanh';
import { apiGiangVien } from '../../../../api/giangvien';
import { useLopGiangDay } from '../../layout/dulieulophoc';
import { DangTai, HocVien, TimKiem, BangDuLieu, khopTimKiem, useDuLieu } from '../dungchung/dungchung';
import { TaiDanhSach } from './taidanhsach';
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


const PAGE_SIZE = 10;
const formatWeekday = day => (day === 6 ? 'CN' : `T${day + 2}`);

export default function LopHoc() {
  const { t: uiT } = useUiLanguage()

  const { data, error, reload } = useDuLieu(() => apiGiangVien.classes());
  if (!data) return <DangTai error={uiT(error)} retry={reload} />;
  if (data.length === 0) {
    return (
      <div className="u-page lc-page">
        <Card>
          <p className="lc-empty">{uiT("Bạn hiện chưa được phân công lớp học nào. Khi Quản lý sắp xếp lịch dạy, danh sách lớp sẽ hiển thị tại đây.")}</p>
        </Card>
      </div>
    );
  }
  return (
    <div className="lc-grid lc-grid--two">
      {data.map(classItem => (
        <Card className="lc-class" key={classItem.id}>
          <span className="lc-card-icon"><BookOpen size={22} /></span>
          <h2>{classItem.name}</h2>
          <p className="u-muted">{classItem.size}{' '}{uiT("học viên ·")}{' '}{classItem.room}</p>
          <p className="u-muted">{uiT(classItem.days.map(formatWeekday).join('-'))} · {classItem.time}</p>
          {classItem.foreignSupport && <Chip tone="blue">{uiT("Tiếng Anh giao tiếp · 30 phút / tuần")}</Chip>}
          <div className="lc-class-rate"><strong>{classItem.rate}%</strong><span>{uiT("điểm danh TB")}</span></div>
          <div className="lc-toolbar">
            {classItem.canTakeAttendance !== false && <Btn to={`/lecturer/diemdanh?classId=${classItem.id}`}>{uiT("Điểm danh")}</Btn>}
            <Btn variant="soft" to={`/lecturer/lophoc/${classItem.id}`} icon={Users}>{uiT("Danh sách")}</Btn>
          </div>
        </Card>
      ))}
    </div>
  );
}

export function DanhSachHocVien() {
  const { t: uiT } = useUiLanguage()

  const classes = useLopGiangDay();
  const { classId } = useParams();
  const selectedClass = classes.find(classItem => classItem.id === classId);
  const subtitle = selectedClass
    ? `${selectedClass.name} · ${selectedClass.size} học viên · ${selectedClass.room}`
    : 'Không tìm thấy lớp';
  useTieuDeTrang(uiT("Danh sách học viên"), uiT(subtitle));
  const remote = useDuLieu(() => apiGiangVien.roster(classId), [classId]);
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(1);
  const [exportOpen, setExportOpen] = useState(false);

  function searchStudents(value) {
    setQuery(value);
    setPage(1);
  }

  if (!selectedClass) return <DangTai error={uiT("Không tìm thấy lớp học.")} />;
  if (!remote.data) return <DangTai error={remote.error} retry={remote.reload} />;
  const students = remote.data.filter(student => khopTimKiem(student, query));
  const pageStart = (page - 1) * PAGE_SIZE;
  const visibleStudents = students.slice(pageStart, pageStart + PAGE_SIZE);
  const pageNumbers = Array.from({ length: Math.ceil(students.length / PAGE_SIZE) }, (_, index) => index + 1);
  const warningCount = remote.data.filter(student => student.rate < 80).length;

  return (
    <div className="u-page lc-page">
      <BackLink to="/lecturer/lophoc">{uiT("Lớp học của tôi")}</BackLink>
      <div className="lc-toolbar">
        <h2 className="u-grow">{selectedClass.name}</h2>
        <TimKiem value={query} onChange={searchStudents} />
        <Btn variant="soft" icon={Download} onClick={() => setExportOpen(true)}>{uiT("Tải danh sách")}</Btn>
        <Btn to={`/lecturer/bangdiem/${selectedClass.canEdit === false ? 'xem' : 'nhap'}?classId=${classId}`}>{selectedClass.canEdit === false ? uiT("Xem bảng điểm") : uiT("Nhập điểm lớp này")}</Btn>
      </div>
      <div className="lc-stats">
        <MiniStat label={uiT("Sĩ số")} value={uiT("{0} học viên", undefined, { "0": remote.data.length })} />
        <MiniStat label={uiT("Chuyên cần TB")} value={`${selectedClass.rate}%`} />
        <MiniStat label={uiT("Lịch học")} value={selectedClass.days.map(formatWeekday).join(' · ')} />
        <MiniStat label={uiT("Cần lưu ý")} value={warningCount} tone="warning" />
      </div>
      <Card pad={false}>
        <BangDuLieu headings={['STT', 'Học viên', 'Ngày sinh', 'SĐT phụ huynh', 'Chuyên cần', 'Trạng thái']}>
          {visibleStudents.map((student, index) => {
            const needsAttention = student.rate < 80;
            return (
              <tr key={student.id}>
                <td>{pageStart + index + 1}</td>
                <td><HocVien student={student} /></td>
                <td>{student.birth}</td>
                <td>{student.phone}</td>
                <td><strong className={needsAttention ? 'lc-warning' : ''}>{student.rate}%</strong></td>
                <td><Chip tone={needsAttention ? 'amber' : 'green'}>{needsAttention ? uiT("Cần lưu ý") : uiT("Đang học")}</Chip></td>
              </tr>
            );
          })}
        </BangDuLieu>
        {students.length === 0 && <p className="lc-empty">{uiT("Không tìm thấy học viên.")}</p>}
        <div className="lc-toolbar lc-pad">
          <span className="u-grow u-muted">{uiT("Hiển thị")}{' '}{Math.min(page * PAGE_SIZE, students.length)} / {students.length}{' '}{uiT("học viên")}</span>
          {pageNumbers.map(pageNumber => (
            <Btn key={pageNumber} variant={page === pageNumber ? 'primary' : 'soft'} onClick={() => setPage(pageNumber)}>
              {pageNumber}
            </Btn>
          ))}
        </div>
      </Card>
      {exportOpen && <TaiDanhSach cls={selectedClass} roster={remote.data} onClose={() => setExportOpen(false)} />}
    </div>
  );
}
