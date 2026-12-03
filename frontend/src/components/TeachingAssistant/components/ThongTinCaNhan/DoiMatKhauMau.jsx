import { useState } from 'react';
import { KeyRound } from 'lucide-react';
import { Btn, Dialog, PasswordField } from '../../../../common/ui';
import { useManager } from '../../../Manager/layout/ManagerContext.jsx';
import { changePassword } from '../../../../api/auth';

export default function PasswordModal({ onClose }) {
  const { notify } = useManager();
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [passwordConfirmation, setPasswordConfirmation] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  async function validatePasswordForm(event) {
    event.preventDefault();
    if (saving) return;
    setError('');
    if (newPassword.length < 8) {
      setError('Mật khẩu mới cần có ít nhất 8 ký tự.');
      return;
    }
    if (newPassword === currentPassword) {
      setError('Mật khẩu mới cần khác mật khẩu hiện tại.');
      return;
    }
    if (newPassword !== passwordConfirmation) {
      setError('Xác nhận mật khẩu chưa trùng khớp.');
      return;
    }
    setSaving(true);
    try {
      await changePassword({ currentPassword, newPassword });
      notify('Đã đổi mật khẩu. Vui lòng đăng nhập lại.');
      window.location.assign('/login');
    } catch (error) {
      setError(error.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog
      title="Đổi mật khẩu"
      subtitle="Cập nhật mật khẩu tài khoản"
      onClose={onClose}
      size="sm"
    >
      <form onSubmit={validatePasswordForm}>
        <div className="ta-dialog-content">
          <p className="ta-muted-note">
            Bạn cần đăng nhập lại sau khi đổi mật khẩu.
          </p>
          <PasswordField
            label="Mật khẩu hiện tại"
            icon={KeyRound}
            value={currentPassword}
            onChange={(event) => setCurrentPassword(event.target.value)}
            autoComplete="off"
            required
          />
          <PasswordField
            label="Mật khẩu mới"
            value={newPassword}
            onChange={(event) => setNewPassword(event.target.value)}
            autoComplete="off"
            required
          />
          <PasswordField
            label="Xác nhận mật khẩu mới"
            value={passwordConfirmation}
            onChange={(event) => setPasswordConfirmation(event.target.value)}
            autoComplete="off"
            required
          />
          {error && (
            <p className="ta-error" role="alert">
              {error}
            </p>
          )}
        </div>
        <div className="ta-dialog-actions">
          <Btn variant="ghost" onClick={onClose}>
            Hủy
          </Btn>
          <Btn type="submit" disabled={saving}>{saving ? 'Đang lưu…' : 'Đổi mật khẩu'}</Btn>
        </div>
      </form>
    </Dialog>
  );
}
