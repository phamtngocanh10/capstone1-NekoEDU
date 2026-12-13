import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Search } from 'lucide-react'
import { MENU, EXTRA_PAGES } from './menu'
import { useManager } from './ManagerContext'
import NotificationMenu from './NotificationMenu'
import AvatarMenu from './AvatarMenu'
import LanguageToggle from '../../../i18n/LanguageToggle'
import { useLanguage as useUiLanguage } from "../../../i18n/LanguageContext";


export default function Header() {
  const { t: uiT } = useUiLanguage()

  const { pathname, search } = useLocation()
  const navigate = useNavigate()
  const { header } = useManager()
  const [query, setQuery] = useState('')
  const currentPage = [...MENU, ...EXTRA_PAGES].find((page) => pathname.startsWith(page.path))
  // Trang con đặt tiêu đề riêng bằng usePageHeader(); trang chính lấy từ menu.js
  const title = header?.title ?? uiT(currentPage?.label) ?? 'NEKO EDU'
  const subtitle = header ? header.subtitle : uiT(currentPage?.subtitle)

  useEffect(() => {
    const params = new URLSearchParams(search)
    setQuery(pathname.startsWith('/hocvien') ? (params.get('q') ?? '') : '')
  }, [pathname, search])

  function handleSearchSubmit(event) {
    event.preventDefault()
    const trimmed = query.trim()
    if (!trimmed) {
      navigate('/hocvien')
      return
    }
    navigate(`/hocvien?q=${encodeURIComponent(trimmed)}`)
  }

  return (
    <header className="header">
      <div>
        <h1>{title}</h1>
        {subtitle && <p>{uiT(subtitle)}</p>}
      </div>

      <div className="header__right">
        <form className="search" role="search" onSubmit={handleSearchSubmit}>
          <Search size={15} />
          <input
            id="manager-global-search"
            name="q"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={uiT("Tìm học viên, lớp học...")}
            aria-label={uiT("Tìm học viên, lớp học")}
          />
        </form>
        <LanguageToggle />
        <NotificationMenu />
        <AvatarMenu />
      </div>
    </header>
  )
}
