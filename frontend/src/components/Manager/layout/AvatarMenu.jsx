import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { KeyRound, LogOut, User } from 'lucide-react'
import useClickOutside from '../../../common/useClickOutside'
import { initialOf, shortName, useManager } from './ManagerContext'
import { logout } from '../../../api/profile'
import { useLanguage as useUiLanguage } from "../../../i18n/LanguageContext";


export default function AvatarMenu({ profilePath = '/thongtincanhan' }) {
  const { t: uiT } = useUiLanguage()

  const navigate = useNavigate()
  const { user, openPasswordModal, notify } = useManager()
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  useClickOutside(ref, () => setOpen(false), open)

  function openProfile() {
    setOpen(false)
    navigate(profilePath)
  }

  function changePassword() {
    setOpen(false)
    openPasswordModal()
  }

  async function handleLogout() {
    setOpen(false)
    try { await logout() } catch (error) { notify(error.message); return }
    localStorage.removeItem('access_token')
    localStorage.removeItem('neko-auth-user')
    navigate('/login', { replace: true })
  }

  return (
    <div className="menu-wrap" ref={ref}>
      <button
        className="user"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((isOpen) => !isOpen)}
      >
        <span className="avatar">{initialOf(user.name)}</span>
        <div>
          <strong translate="no">{shortName(user.name)}</strong>
          <small>{uiT(user.role)}</small>
        </div>
      </button>

      {open && (
        <div className="popover popover--avatar" role="menu">
          <div className="avatar-card">
            <span className="avatar">{initialOf(user.name)}</span>
            <div>
              <strong translate="no">{user.name}</strong>
              <small translate="no">{user.email}</small>
            </div>
          </div>
          <button role="menuitem" className="menu-item" onClick={openProfile}>
            <User size={15} />{' '}{uiT("Thông tin cá nhân")}</button>
          <button role="menuitem" className="menu-item" onClick={changePassword}>
            <KeyRound size={15} />{' '}{uiT("Đổi mật khẩu")}</button>
          <hr />
          <button role="menuitem" className="menu-item menu-item--danger" onClick={handleLogout}>
            <LogOut size={15} />{' '}{uiT("Đăng xuất")}</button>
        </div>
      )}
    </div>
  )
}
