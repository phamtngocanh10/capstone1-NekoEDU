import { useEffect, useState } from 'react';
import { BookOpen, CalendarDays, Clock3, GraduationCap, MapPin, Users } from 'lucide-react';
import { Btn, Card, Chip, Progress, SearchBox } from '../../../../common/ui/index';
import { useStudentParent } from '../../layout/NguCanhHocVien';
import { StatusBadge, SectionHeader, EmptyState } from '../shared/DungChung';
import { formatDate, formatCurrency, filterByQuery } from '../shared/tienIch';
import RegistrationModal from './XacNhanDangKy';
import { formatCourseWeekdays } from './lichHocKhoa';
import '../../styles/hoc-tap.css';
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


export default function MyCourses() {
  const { t: uiT } = useUiLanguage()

  const { data, student, enrolledCourses } = useStudentParent();
  const [query, setQuery] = useState('');
  const [registrationCourse, setRegistrationCourse] = useState(null);
  const enrollments = data.ghiDanh.filter((enrollment) => enrollment.maHocVien === student.ma);
  const registeredCourseIds = new Set(
    enrollments
      .filter((enrollment) => ['dangHoc', 'choXacNhan'].includes(enrollment.trangThai))
      .map((enrollment) => enrollment.maKhoa)
  );
  const suggestedCourses = filterByQuery(
    data.khoaHoc.filter((course) => !registeredCourseIds.has(course.ma)),
    query,
    (course) => `${course.ten} ${course.moTa}`
  );
  const pendingRegistrations = enrollments.filter(
    (enrollment) => enrollment.trangThai === 'choXacNhan'
  );

  useEffect(() => {
    setRegistrationCourse(null);
    setQuery('');
  }, [student.ma]);

  return (
    <div className="sp-page sp-study-page">
      <section className="sp-stack">
        <SectionHeader title={uiT("Đang theo học")} description={uiT("Khóa học hiện tại của {0}", undefined, { "0": student.ten })} />
        {enrolledCourses.length ? (
          enrolledCourses.map((courseDetails) => (
            <Card key={courseDetails.ma} className="sp-enrolled-course">
              <span className="sp-study-icon">
                <BookOpen size={26} />
              </span>
              <div className="sp-enrolled-course__content">
                <div className="sp-study-title-row">
                  <h2>{courseDetails.ten}</h2>
                  <StatusBadge status="dangHoc" />
                </div>
                <p className="sp-study-meta">
                  <GraduationCap size={14} />
                  {courseDetails.giangVien}
                  <MapPin size={14} />
                  {courseDetails.phong}
                </p>
                <p className="sp-study-meta">
                  <CalendarDays size={14} />
                  {uiT(formatCourseWeekdays(courseDetails))}
                  <Clock3 size={14} />
                  {courseDetails.gioBatDau} – {courseDetails.gioKetThuc}
                </p>
                <div className="sp-course-progress">
                  <span>{uiT("Tiến độ: Tuần")}{' '}{courseDetails.tuanHienTai}/{courseDetails.tongSoTuan}
                  </span>
                  <Progress
                    value={courseDetails.tuanHienTai}
                    max={courseDetails.tongSoTuan}
                    label={uiT("Tiến độ {0}", undefined, { "0": courseDetails.ten })}
                  />
                </div>
              </div>
              <Btn to={`/student/khoahoc/${courseDetails.ma}`} variant="soft">{uiT("Xem chi tiết")}</Btn>
            </Card>
          ))
        ) : (
          <EmptyState
            title={uiT("Chưa có khóa học đang theo học")}
            description={uiT("Chọn một khóa phù hợp ở bên dưới để gửi đăng ký đến trung tâm.")}
          />
        )}
      </section>

      {pendingRegistrations.length > 0 && (
        <Card className="sp-stack">
          <SectionHeader title={uiT("Đăng ký đang chờ xác nhận")} />
          {pendingRegistrations.map((enrollment) => (
            <div className="sp-study-title-row" key={enrollment.ma}>
              <div>
                <strong>
                  {data.khoaHoc.find((course) => course.ma === enrollment.maKhoa)?.ten ??
                    uiT("Khóa học")}
                </strong>
                <p className="sp-muted">{uiT("Đăng ký ngày")}{' '}{formatDate(enrollment.ngayDangKy)}{' '}{uiT("· Chờ trung tâm xác nhận")}</p>
              </div>
              <StatusBadge status="choXacNhan" />
            </div>
          ))}
        </Card>
      )}

      <section className="sp-stack">
        <SectionHeader
          title={uiT("Khóa học có thể đăng ký thêm")}
        >
          <SearchBox value={query} onChange={setQuery} placeholder={uiT("Tìm khóa học...")} />
        </SectionHeader>
        {suggestedCourses.length ? (
          <div className="sp-grid-3 sp-course-grid">
            {suggestedCourses.map((courseDetails, index) => (
              <Card
                key={courseDetails.ma}
                className={`sp-course-card sp-course-card--${index % 3}`}
              >
                <div className="sp-course-card__visual">
                  <GraduationCap size={36} />
                  <Chip tone="blue">{courseDetails.nhom}</Chip>
                </div>
                <div className="sp-course-card__body">
                  <h3>{courseDetails.ten}</h3>
                  {courseDetails.moTa && <p>{courseDetails.moTa}</p>}
                  <div className="sp-study-meta">
                    <CalendarDays size={14} />
                    {courseDetails.soBuoi}{' '}{uiT("buổi")}<Users size={14} />
                    {courseDetails.siSo}/{courseDetails.sucChua}{' '}{uiT("học viên")}</div>
                  <div className="sp-course-card__foot">
                    <strong>
                      <small>{uiT("Học phí chuẩn / 8 buổi")}</small>
                      <br />
                      {formatCurrency(courseDetails.hocPhi)}
                    </strong>
                    <Btn size="sm" onClick={() => setRegistrationCourse(courseDetails)}>{uiT("Đăng ký")}</Btn>
                  </div>
                </div>
              </Card>
            ))}
          </div>
        ) : (
          <EmptyState
            title={uiT("Không có khóa học phù hợp")}
            description={
              query
                ? uiT("Thử tìm bằng từ khóa khác.")
                : uiT("Các đăng ký của học viên đã nằm trong danh sách đang học hoặc chờ xác nhận.")
            }
          />
        )}
      </section>
      {registrationCourse && (
        <RegistrationModal
          course={registrationCourse}
          onClose={() => setRegistrationCourse(null)}
        />
      )}
    </div>
  );
}
