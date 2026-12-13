import { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { KeyRound, LogOut, User } from 'lucide-react';
import PasswordModal from '../components/ThongTinCaNhan/DoiMatKhauMau';
import useClickOutside from '../../../common/useClickOutside';
import { useStudentParent } from './NguCanhHocVien';
import { logoutStudentParent } from '../data/duLieuDangNhap';
import { useLanguage as useUiLanguage } from "../../../i18n/LanguageContext";


export default function AccountMenu() {
  const { t: uiT } = useUiLanguage()

  const { data, notify } = useStudentParent();
  const navigate = useNavigate();
  const [isOpen, setIsOpen] = useState(false);
  const [passwordOpen, setPasswordOpen] = useState(false);
  const containerRef = useRef(null);
  useClickOutside(containerRef, () => setIsOpen(false), isOpen);
  const account = data.taiKhoan;
  async function logout() {
    try {
      await logoutStudentParent();
      navigate('/login', { replace: true });
    } catch (error) {
      notify(error.message);
    }
  }
  return (
    <div className="menu-wrap" ref={containerRef}>
      <button
        type="button"
        className="user"
        aria-label={uiT("Menu tài khoản")}
        aria-haspopup="menu"
        aria-expanded={isOpen}
        onClick={() => setIsOpen((value) => !value)}
      >
        <span className="avatar">
          {account.anhDaiDien ? (
            <img src={account.anhDaiDien} alt={account.ten} />
          ) : (
            account.ten.trim().split(/\s+/).at(-1).charAt(0)
          )}
        </span>
        <div>
          <strong translate="no">{account.ten.split(' ').slice(-2).join(' ')}</strong>
          <small>{uiT("Học viên/PH")}</small>
        </div>
      </button>
      {isOpen && (
        <div className="popover sp-user-menu" role="menu">
          <div className="sp-user-summary">
            <strong translate="no">{account.ten}</strong>
            <small translate="no">{account.email}</small>
          </div>
          <button
            className="menu-item"
            role="menuitem"
            onClick={() => {
              setIsOpen(false);
              navigate('/student/thongtincanhan');
            }}
          >
            <User size={16} />{uiT("Thông tin cá nhân")}</button>
          <button className="menu-item" role="menuitem" onClick={() => { setIsOpen(false); setPasswordOpen(true); }}>
            <KeyRound size={16} />{' '}{uiT("Đổi mật khẩu")}</button>
          <hr />
          <button className="menu-item menu-item--danger" role="menuitem" onClick={logout}>
            <LogOut size={16} />{uiT("Đăng xuất")}</button>
        </div>
      )}
      {passwordOpen && <PasswordModal onClose={() => setPasswordOpen(false)} />}
    </div>
  );
}
