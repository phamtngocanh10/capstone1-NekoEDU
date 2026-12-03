import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Btn, PasswordField } from '../../../../common/ui';
import { changePassword } from '../../../../api/auth';
import { Dialog } from '../shared/DungChung';

export default function PasswordModal({ onClose }) {
  const navigate = useNavigate();
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  async function submit(event) {
    event.preventDefault();
    if (submitting) return;
    setError('');
    if (newPassword !== confirmPassword) { setError('Xác nhận mật khẩu chưa trùng khớp.'); return; }
    setSubmitting(true);
    try {
      await changePassword({ currentPassword, newPassword });
      navigate('/login', { replace: true });
    } catch (failure) { setError(failure.response?.data?.message || failure.message); }
    finally { setSubmitting(false); }
  }
  return (
    <Dialog title="Đổi mật khẩu" subtitle="Đăng nhập lại sau khi đổi mật khẩu thành công" size="sm" onClose={onClose}>
      <form onSubmit={submit}><div className="sp-dialog-body sp-stack">
        <PasswordField label="Mật khẩu hiện tại" value={currentPassword} required autoComplete="current-password" onChange={(event) => setCurrentPassword(event.target.value)} />
        <PasswordField label="Mật khẩu mới" value={newPassword} required minLength={8} maxLength={100} autoComplete="new-password" onChange={(event) => setNewPassword(event.target.value)} />
        <PasswordField label="Xác nhận mật khẩu mới" value={confirmPassword} required autoComplete="new-password" onChange={(event) => setConfirmPassword(event.target.value)} />
        {error && <p className="sp-error" role="alert">{error}</p>}
      </div><div className="sp-dialog-actions"><Btn variant="ghost" onClick={onClose}>Đóng</Btn><Btn type="submit" disabled={submitting}>Đổi mật khẩu</Btn></div></form>
    </Dialog>
  );
}
