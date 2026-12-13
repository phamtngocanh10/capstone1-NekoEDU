import { Link, NavLink } from 'react-router-dom';
import { GraduationCap } from 'lucide-react';
import { DANH_SACH_MENU } from './menu';
import { useLanguage as useUiLanguage } from "../../../i18n/LanguageContext";


export default function ThanhBen({ dangMo, dongMenu }) {
  const { t: uiT } = useUiLanguage()

  return (
    <aside className={`sidebar lc-sidebar ${dangMo ? 'is-open' : ''}`}>
      <Link to="/lecturer/tongquan" className="sidebar__brand" onClick={dongMenu}>
        <span className="logo"><GraduationCap size={20} /></span>
        <span><strong>NEKO EDU</strong><small>English Center Platform</small></span>
      </Link>
      <div className="sidebar__role"><strong>{uiT("Giảng viên")}</strong><small>{uiT("Giảng dạy và chấm điểm")}</small></div>
      <nav className="sidebar__nav">
        {DANH_SACH_MENU.map(({ path, label, icon: BieuTuong }) => (
          <NavLink key={path} to={`/lecturer/${path}`} className="nav-item" onClick={dongMenu}>
            <BieuTuong size={17} /><span>{uiT(label)}</span>
          </NavLink>
        ))}
      </nav>
    </aside>
  );
}
