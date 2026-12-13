import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { CheckCheck, MessageSquare, Send } from 'lucide-react';
import { BackLink, Btn, Card, Chip, TextAreaField } from '../../../../common/ui/index';
import { useStudentParent } from '../../layout/NguCanhHocVien';
import { SectionHeader, EmptyState } from '../shared/DungChung';
import { formatDateTime } from '../shared/tienIch';
import '../../styles/hoc-phi-thong-bao.css';
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


export default function NotificationReply() {
  const { t: uiT } = useUiLanguage()

  const { maThongBao: notificationId } = useParams();
  const {
    data,
    student,
    notifications,
    sendNotificationFeedback: sendReply,
    notify,
  } = useStudentParent();
  const [content, setContent] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const notification = notifications.find((replyItem) => replyItem.ma === notificationId);
  useEffect(() => {
    setContent('');
    setError('');
  }, [student.ma, notificationId]);
  if (!notification)
    return (
      <EmptyState
        title={uiT("Không tìm thấy thông báo")}
        description={uiT("Chọn một thông báo của học viên hiện tại để gửi phản hồi.")}
      >
        <Btn to="/student/thongbao" variant="soft">{uiT("Về danh sách thông báo")}</Btn>
      </EmptyState>
    );
  const replies = data.phanHoiThongBao.filter(
    (replyItem) => replyItem.maThongBao === notificationId && replyItem.maHocVien === student.ma
  );

  async function submitReply(event) {
    event.preventDefault();
    if (submitting) return;
    setError('');
    setSubmitting(true);
    try {
      await sendReply({ maThongBao: notificationId, noiDung: content.trim() });
      setContent('');
      notify('Đã gửi phản hồi đến trung tâm.');
    } catch (saveError) {
      setError(saveError.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="sp-page sp-notification-reply" key={`${student.ma}:${notificationId}`}>
      <BackLink to={`/student/thongbao/${notificationId}`}>{uiT("Chi tiết thông báo")}</BackLink>
      <Card className="sp-reply-card">
        <div className="sp-reply-about">
          <MessageSquare size={23} />
          <div>
            <h2>{uiT("Về thông báo:")}{' '}<span translate="no">{notification.tieuDe}</span></h2>
            <p>
              {notification.nguoiGui} · NEKO EDU · {formatDateTime(notification.ngayGui)}
            </p>
            {notification.quanTrong && <Chip tone="amber">{uiT("Quan trọng")}</Chip>}
          </div>
        </div>
        <form onSubmit={submitReply} className="sp-stack">
          <TextAreaField
            label={uiT("Nội dung phản hồi của bạn")}
            placeholder={uiT("Nhập câu hỏi hoặc phản hồi của bạn về thông báo này...")}
            value={content}
            onChange={(event) => setContent(event.target.value)}
            required
            maxLength={2000}
            rows={6}
          />
          <span className="sp-reply-counter">{content.length}{uiT("/2000 ký tự")}</span>
          <p className="sp-note">{uiT("Phản hồi được gửi đến trung tâm và lưu trong lịch sử bên dưới.")}</p>
          {error && (
            <p className="sp-error" role="alert">
              {uiT(error)}
            </p>
          )}
          <div>
            <Btn type="submit" icon={Send} disabled={submitting || !content.trim()}>{uiT("Gửi phản hồi")}</Btn>
          </div>
        </form>
      </Card>
      <Card className="sp-reply-history">
        <SectionHeader
          title={uiT("Phản hồi đã gửi")}
          description={uiT("Lịch sử phản hồi của {0} cho thông báo này", undefined, { "0": student.ten })}
        />
        {replies.length ? (
          <div>
            {[...replies].reverse().map((replyItem) => (
              <article key={replyItem.ma}>
                <div className="sp-toolbar">
                  <strong>{student.ten}</strong>
                  <span>
                    <CheckCheck size={14} />{' '}{uiT("Đã gửi đến trung tâm")}</span>
                </div>
                <p translate="no">{replyItem.noiDung}</p>
                <time dateTime={replyItem.ngayGui}>{formatDateTime(replyItem.ngayGui)}</time>
              </article>
            ))}
          </div>
        ) : (
          <EmptyState
            title={uiT("Chưa có phản hồi")}
            description={uiT("Phản hồi đã gửi sẽ được hiển thị ở đây.")}
          />
        )}
      </Card>
    </div>
  );
}
