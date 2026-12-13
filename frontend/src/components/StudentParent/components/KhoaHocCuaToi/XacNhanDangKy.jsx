import { useEffect, useState } from 'react';
import { CheckCircle2, GraduationCap } from 'lucide-react';
import { Btn, CheckRow, InfoGrid, RadioChips, SelectField } from '../../../../common/ui/index';
import { useStudentParent } from '../../layout/NguCanhHocVien';
import { Dialog } from '../shared/DungChung';
import { formatDate, formatCurrency } from '../shared/tienIch';
import { formatCourseWeekdays } from './lichHocKhoa';
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


const PAYMENT_METHODS = [
  { value: 'chuyenKhoan', label: 'Chuyển khoản ngân hàng' },
  { value: 'tienMat', label: 'Tiền mặt tại quầy' },
];

export default function RegistrationModal({ course: courseDetails, onClose }) {
  const { t: uiT } = useUiLanguage()

  const { data, student, registerCourse, notify } = useStudentParent();
  const [studentId, setStudentId] = useState(student.ma);
  const [paymentMethod, setPaymentMethod] = useState('chuyenKhoan');
  const [acceptedPolicy, setAcceptedPolicy] = useState(false);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    setStudentId(student.ma);
    setAcceptedPolicy(false);
    setError('');
  }, [student.ma, courseDetails.ma]);

  async function submitRegistration(event) {
    event.preventDefault();
    if (submitting) return;
    if (!acceptedPolicy) {
      setError('Vui lòng đọc và đồng ý với chính sách học phí, quy định của trung tâm.');
      return;
    }
    setSubmitting(true);
    try {
      await registerCourse({ maKhoa: courseDetails.ma, maHocVien: studentId, phuongThuc: paymentMethod });
      notify(
        'Đã gửi đăng ký. Trung tâm sẽ kiểm tra và xác nhận lớp học.'
      );
      onClose();
    } catch (registrationError) {
      setError(registrationError.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog title={uiT("Xác nhận đăng ký")} subtitle={courseDetails.moTa} onClose={onClose}>
      <form onSubmit={submitRegistration}>
        <div className="sp-dialog-body sp-stack">
          <div className="sp-course-confirm">
            <span className="sp-study-icon">
              <GraduationCap size={25} />
            </span>
            <div>
              <h3>{courseDetails.ten}</h3>
              <p>
                {courseDetails.soBuoi}{' '}{uiT("buổi ·")}{' '}{uiT(formatCourseWeekdays(courseDetails))}
              </p>
            </div>
            <strong>{formatCurrency(courseDetails.hocPhi)}</strong>
          </div>
          <InfoGrid
            items={[
              { label: 'Khai giảng dự kiến', value: formatDate(courseDetails.ngayKhaiGiang) },
              {
                label: 'Giờ học · Phòng',
                value: `${courseDetails.gioBatDau} – ${courseDetails.gioKetThuc} · ${courseDetails.phong}`,
              },
            ]}
          />
          <SelectField
            label={uiT("Học viên đăng ký")}
            required
            value={studentId}
            onChange={(event) => {
              setStudentId(event.target.value);
              setError('');
            }}
            options={data.hocVien.map((studentDetails) => ({
              value: studentDetails.ma,
              label: `${studentDetails.ten} (${studentDetails.maSo})`,
            }))}
          />
          <RadioChips
            label={uiT("Hình thức thanh toán")}
            options={PAYMENT_METHODS}
            value={paymentMethod}
            onChange={setPaymentMethod}
            cols={1}
          />
          <details className="sp-study-policy">
            <summary>{uiT("Chính sách học phí và quy định của trung tâm")}</summary>
            <p>{uiT("Học phí áp dụng cho khóa được chọn. Trung tâm cần xác nhận đăng ký và chỗ học trước khi hướng dẫn thanh toán. Thay đổi lịch hoặc bảo lưu cần được trung tâm xác nhận.")}</p>
            <p>{uiT("Thao tác đăng ký gửi thông tin đến trung tâm để xét duyệt. Việc thu học phí được xác nhận riêng sau khi đối soát.")}</p>
          </details>
          <CheckRow checked={acceptedPolicy} onChange={setAcceptedPolicy}>{uiT("Tôi đồng ý với chính sách học phí và quy định của trung tâm.")}</CheckRow>
          <p className="sp-note">{uiT("Đăng ký sẽ được trung tâm duyệt trước khi xếp lớp. Hình thức thanh toán là lựa chọn dự kiến.")}</p>
          {error && (
            <p className="sp-error" role="alert">
              {uiT(error)}
            </p>
          )}
        </div>
        <div className="sp-dialog-actions">
          <Btn variant="muted" onClick={onClose}>{uiT("Hủy")}</Btn>
          <Btn type="submit" icon={CheckCircle2} disabled={submitting}>{uiT("Đăng ký")}</Btn>
        </div>
      </form>
    </Dialog>
  );
}
