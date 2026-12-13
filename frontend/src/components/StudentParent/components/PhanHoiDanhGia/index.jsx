import { useState } from 'react';
import {
  CalendarOff,
  CheckCircle2,
  GraduationCap,
  HeartHandshake,
  MessageSquare,
  Send,
  ShieldCheck,
  Star,
} from 'lucide-react';
import { Btn, Card, CardHead, Chip, Pills, SelectField, TextAreaField, TextField } from '../../../../common/ui';
import { useStudentParent } from '../../layout/NguCanhHocVien';
import { EmptyState } from '../shared/DungChung';
import { formatDate, getCourseName } from '../shared/tienIch';
import ReviewForm from './BieuMauDanhGia';
import '../../styles/ca-nhan.css';
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


const REQ_STATUS = {
  PENDING: { label: 'Chờ trung tâm duyệt', tone: 'amber' },
  APPROVED: { label: 'Đã duyệt', tone: 'green' },
  REJECTED: { label: 'Đã từ chối', tone: 'red' },
  RESOLVED: { label: 'Đã xử lý', tone: 'green' },
};

const FEEDBACK_CATEGORIES = ['Lớp học', 'Giảng viên', 'Học phí', 'Cơ sở vật chất', 'Dịch vụ', 'Khác'];

function ReviewScore({ review }) {
  const { t: uiT } = useUiLanguage()

  const averageRating = (review.chatLuongGiangDay + review.coSoVatChat + review.hoTroTrungTam) / 3;
  return (
    <span
      className="sp-review-score"
      aria-label={uiT("Đánh giá trung bình {0} trên 5 sao", undefined, { "0": averageRating.toFixed(1) })}
    >
      {Array.from({ length: 5 }, (_, index) => (
        <Star
          key={index}
          size={14}
          fill={index + 1 <= Math.round(averageRating) ? 'currentColor' : 'none'}
          aria-hidden="true"
        />
      ))}
      <strong>{averageRating.toFixed(1)}/5</strong>
    </span>
  );
}

export default function Reviews() {
  const { t: uiT } = useUiLanguage()

  const {
    data,
    student,
    enrolledCourses,
    submitCourseReview: submitReview,
    submitLeaveRequest,
    submitFeedback,
    notify,
  } = useStudentParent();
  const [tab, setTab] = useState('review');

  // Form gửi đơn nghỉ học / bảo lưu (HSPH12)
  const todayIso = new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Ho_Chi_Minh' });
  const [leaveType, setLeaveType] = useState('HOLD');
  const [fromDate, setFromDate] = useState(todayIso);
  const [toDate, setToDate] = useState(todayIso);
  const [leaveReason, setLeaveReason] = useState('');
  const [leaveSubmitting, setLeaveSubmitting] = useState(false);
  const [leaveError, setLeaveError] = useState('');

  // Form gửi góp ý / khiếu nại độc lập (HSPH13)
  const [fbCategory, setFbCategory] = useState('Lớp học');
  const [fbTitle, setFbTitle] = useState('');
  const [fbContent, setFbContent] = useState('');
  const [fbSubmitting, setFbSubmitting] = useState(false);
  const [fbError, setFbError] = useState('');

  const reviews = (data.danhGia || [])
    .filter((review) => review.maHocVien === student.ma)
    .sort((previous, next) => new Date(next.ngayGui) - new Date(previous.ngayGui));

  const leaveRequests = (data.donNghiBaoLuu || [])
    .filter((item) => item.maHocVien === student.ma);

  const feedbacks = data.khieuNaiGopY || [];

  async function handleLeaveSubmit(event) {
    event.preventDefault();
    if (leaveSubmitting) return;
    setLeaveError('');
    if (!fromDate || !toDate || toDate < fromDate) {
      setLeaveError('Ngày kết thúc phải lớn hơn hoặc bằng ngày bắt đầu.');
      return;
    }
    if (leaveReason.trim().length < 3) {
      setLeaveError('Vui lòng nhập lý do xin nghỉ hoặc bảo lưu (tối thiểu 3 ký tự).');
      return;
    }
    setLeaveSubmitting(true);
    try {
      await submitLeaveRequest({ loaiDon: leaveType, tuNgay: fromDate, denNgay: toDate, lyDo: leaveReason.trim() });
      setLeaveReason('');
      notify('Đã gửi yêu cầu nghỉ học / bảo lưu đến trung tâm để xét duyệt.');
    } catch (err) {
      setLeaveError(err.message);
    } finally {
      setLeaveSubmitting(false);
    }
  }

  async function handleFeedbackSubmit(event) {
    event.preventDefault();
    if (fbSubmitting) return;
    setFbError('');
    if (fbTitle.trim().length < 2 || fbContent.trim().length < 5) {
      setFbError('Vui lòng nhập đầy đủ tiêu đề và nội dung góp ý / khiếu nại.');
      return;
    }
    setFbSubmitting(true);
    try {
      await submitFeedback({ phanLoai: fbCategory, tieuDe: fbTitle.trim(), noiDung: fbContent.trim() });
      setFbTitle('');
      setFbContent('');
      notify('Đã gửi phản hồi / khiếu nại đến quản lý trung tâm.');
    } catch (err) {
      setFbError(err.message);
    } finally {
      setFbSubmitting(false);
    }
  }

  return (
    <div className="sp-page sp-reviews">
      <div className="sp-toolbar">
        <Pills
          value={tab}
          onChange={setTab}
          items={[
            { value: 'review', label: `Đánh giá lớp học (${reviews.length})` },
            { value: 'leave', label: `Đơn nghỉ học / Bảo lưu (${leaveRequests.length})` },
            { value: 'feedback', label: `Góp ý & Khiếu nại (${feedbacks.length})` },
          ]}
        />
      </div>

      {tab === 'review' && (
        <>
          <div className="sp-split sp-reviews__top">
            <ReviewForm
              key={student.ma}
              enrolledCourses={enrolledCourses}
              student={student}
              submitReview={submitReview}
              notify={notify}
            />
            <aside className="sp-stack">
              <Card className="sp-review-benefits">
                <span className="sp-review-benefits__icon">
                  <HeartHandshake size={24} />
                </span>
                <h2>{uiT("Vì sao đánh giá của bạn quan trọng?")}</h2>
                <ul>
                  <li>
                    <GraduationCap size={19} />
                    <span>{uiT("Giúp trung tâm cải thiện chất lượng giảng dạy từng lớp học.")}</span>
                  </li>
                  <li>
                    <CheckCircle2 size={19} />
                    <span>{uiT("Hỗ trợ quản lý theo dõi hiệu quả giảng viên chính xác hơn.")}</span>
                  </li>
                  <li>
                    <ShieldCheck size={19} />
                    <span>{uiT("Mọi đánh giá đều ẩn danh với giảng viên đứng lớp.")}</span>
                  </li>
                </ul>
              </Card>
              <div className="sp-note sp-review-note">
                <MessageSquare size={19} />
                <span>{uiT("Mỗi góp ý là một bước giúp trải nghiệm học tập của con tốt hơn.")}</span>
              </div>
            </aside>
          </div>

          <Card>
            <CardHead title={uiT("Đánh giá đã gửi")} sub={uiT("Lịch sử đánh giá của {0}", undefined, { "0": student.ten })} />
            {reviews.length ? (
              <div className="sp-review-history">
                {reviews.map((review) => (
                  <article className="sp-review-history__item" key={review.ma}>
                    <div className="sp-review-history__top">
                      <div>
                        <strong>{getCourseName(data, review.maKhoa)}</strong>
                        <span>{formatDate(review.ngayGui)}</span>
                      </div>
                      <ReviewScore review={review} />
                    </div>
                    <p>{review.nhanXet}</p>
                    <div className="sp-review-history__bottom">
                      <Chip tone="green" icon={CheckCircle2}>{uiT("Đã gửi")}</Chip>
                      <span>{uiT("Giảng dạy")}{' '}{review.chatLuongGiangDay}{uiT("/5 · Cơ sở vật chất")}{' '}{review.coSoVatChat}{uiT("/5 · Hỗ trợ")}{' '}{review.hoTroTrungTam}/5
                      </span>
                    </div>
                  </article>
                ))}
              </div>
            ) : (
              <EmptyState
                title={uiT("Chưa có đánh giá")}
                description={uiT("Đánh giá bạn gửi cho học viên này sẽ được lưu tại đây.")}
              />
            )}
          </Card>
        </>
      )}

      {tab === 'leave' && (
        <>
          <Card>
            <CardHead
              title={uiT("Gửi yêu cầu nghỉ học / bảo lưu")}
              sub={uiT("Áp dụng cho học viên {0} ({1}) — Quản lý sẽ xét duyệt và cập nhật trạng thái học", undefined, { "0": student.ten, "1": student.maSo })}
            />
            <form onSubmit={handleLeaveSubmit} className="sp-stack">
              <div className="u-grid u-grid--3">
                <SelectField
                  label={uiT("Loại yêu cầu")}
                  value={leaveType}
                  disabled={leaveSubmitting}
                  onChange={(e) => setLeaveType(e.target.value)}
                  options={[
                    { value: 'HOLD', label: 'Bảo lưu khóa học' },
                    { value: 'LEAVE', label: 'Xin nghỉ học' },
                  ]}
                />
                <TextField
                  label={uiT("Từ ngày")}
                  type="date"
                  value={fromDate}
                  disabled={leaveSubmitting}
                  onChange={(e) => setFromDate(e.target.value)}
                  required
                />
                <TextField
                  label={uiT("Đến ngày")}
                  type="date"
                  min={fromDate}
                  value={toDate}
                  disabled={leaveSubmitting}
                  onChange={(e) => setToDate(e.target.value)}
                  required
                />
              </div>
              <TextAreaField
                label={uiT("Lý do xin nghỉ / bảo lưu")}
                placeholder={uiT("Trình bày rõ lý do và thời gian dự kiến quay lại học (nếu bảo lưu)...")}
                value={leaveReason}
                disabled={leaveSubmitting}
                maxLength={500}
                rows={4}
                onChange={(e) => setLeaveReason(e.target.value)}
                required
              />
              {leaveError && <p className="sp-error" role="alert">{uiT(leaveError)}</p>}
              <div>
                <Btn type="submit" icon={CalendarOff} disabled={leaveSubmitting}>
                  {leaveSubmitting ? uiT("Đang gửi đơn…") : uiT("Gửi đơn xét duyệt")}
                </Btn>
              </div>
            </form>
          </Card>

          <Card>
            <CardHead title={uiT("Lịch sử đơn nghỉ học / bảo lưu")} sub={uiT("Các yêu cầu đã gửi cho {0}", undefined, { "0": student.ten })} />
            {leaveRequests.length ? (
              <div className="sp-review-history">
                {leaveRequests.map((req) => {
                  const st = REQ_STATUS[req.trangThai] ?? { label: req.trangThai, tone: 'gray' };
                  return (
                    <article className="sp-review-history__item" key={req.ma}>
                      <div className="sp-review-history__top">
                        <div>
                          <strong>{req.loaiDon === 'HOLD' ? uiT("Đơn bảo lưu") : uiT("Đơn xin nghỉ học")} · {req.maDon}</strong>
                          <span>{uiT("Từ")}{' '}{formatDate(req.tuNgay)}{' '}{uiT("đến")}{' '}{formatDate(req.denNgay)}</span>
                        </div>
                        <Chip tone={st.tone}>{uiT(st.label)}</Chip>
                      </div>
                      <p>{req.lyDo}</p>
                      {req.phanHoiQuanLy && (
                        <p className="sp-muted"><strong>{uiT("Phản hồi trung tâm:")}</strong> {req.phanHoiQuanLy}</p>
                      )}
                    </article>
                  );
                })}
              </div>
            ) : (
              <EmptyState
                title={uiT("Chưa có đơn xin nghỉ hoặc bảo lưu")}
                description={uiT("Khi bạn gửi yêu cầu bảo lưu hoặc nghỉ học, tiến độ duyệt sẽ hiển thị tại đây.")}
              />
            )}
          </Card>
        </>
      )}

      {tab === 'feedback' && (
        <>
          <Card>
            <CardHead
              title={uiT("Gửi góp ý / khiếu nại trực tiếp tới trung tâm")}
              sub={uiT("Mọi ý kiến về lớp học, giảng viên, học phí hoặc dịch vụ sẽ được Ban Quản lý tiếp nhận và phản hồi")}
            />
            <form onSubmit={handleFeedbackSubmit} className="sp-stack">
              <div className="u-grid u-grid--2">
                <SelectField
                  label={uiT("Phân loại")}
                  value={fbCategory}
                  disabled={fbSubmitting}
                  onChange={(e) => setFbCategory(e.target.value)}
                  options={FEEDBACK_CATEGORIES.map((c) => ({ value: c, label: c }))}
                />
                <TextField
                  label={uiT("Tiêu đề")}
                  placeholder={uiT("VD: Góp ý thời gian trao đổi sau giờ học")}
                  value={fbTitle}
                  maxLength={150}
                  disabled={fbSubmitting}
                  onChange={(e) => setFbTitle(e.target.value)}
                  required
                />
              </div>
              <TextAreaField
                label={uiT("Nội dung chi tiết")}
                placeholder={uiT("Mô tả cụ thể sự việc hoặc góp ý của bạn để trung tâm hỗ trợ nhanh nhất...")}
                value={fbContent}
                maxLength={2000}
                rows={4}
                disabled={fbSubmitting}
                onChange={(e) => setFbContent(e.target.value)}
                required
              />
              {fbError && <p className="sp-error" role="alert">{uiT(fbError)}</p>}
              <div>
                <Btn type="submit" icon={Send} disabled={fbSubmitting}>
                  {fbSubmitting ? uiT("Đang gửi…") : uiT("Gửi phản hồi / khiếu nại")}
                </Btn>
              </div>
            </form>
          </Card>

          <Card>
            <CardHead title={uiT("Lịch sử góp ý & khiếu nại đã gửi")} />
            {feedbacks.length ? (
              <div className="sp-review-history">
                {feedbacks.map((fb) => {
                  const st = REQ_STATUS[fb.trangThai] ?? { label: fb.trangThai, tone: 'amber' };
                  return (
                    <article className="sp-review-history__item" key={fb.ma}>
                      <div className="sp-review-history__top">
                        <div>
                          <strong>[{fb.phanLoai}] {fb.tieuDe}</strong>
                          <span>{formatDate(fb.ngayGui)}</span>
                        </div>
                        <Chip tone={st.tone}>{uiT(st.label)}</Chip>
                      </div>
                      <p>{fb.noiDung}</p>
                    </article>
                  );
                })}
              </div>
            ) : (
              <EmptyState
                title={uiT("Chưa có góp ý hoặc khiếu nại")}
                description={uiT("Các phản hồi độc lập gửi tới trung tâm sẽ lưu kèm trạng thái xử lý tại đây.")}
              />
            )}
          </Card>
        </>
      )}
    </div>
  );
}
