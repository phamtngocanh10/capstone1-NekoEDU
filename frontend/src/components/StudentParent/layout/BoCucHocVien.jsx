import { useEffect, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { Menu, RotateCcw, X } from 'lucide-react';
import Toast from '../../../common/Toast';
import { StudentParentProvider, useStudentParent } from './NguCanhHocVien';
import { getPageInfo } from './menu';
import Sidebar from './ThanhBen';
import GlobalSearch from './TimKiemChung';
import NotificationMenu from './MenuThongBao';
import { PasswordDialog } from '../../Manager/components/ThongTinCaNhan/ChangePasswordModal';
import AccountMenu from './MenuTaiKhoan';
import '../../../styles/student-parent.css';

function StudentShell() {
  const {
    data,
    student,
    enrolledCourses,
    selectStudent,
    refreshData,
    notify,
    toastMessage,
    clearToast,
  } = useStudentParent();
  const [passwordOpen, setPasswordOpen] = useState(false);
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const { pathname } = useLocation();
  const pageInfo = getPageInfo(pathname, student, data.taiKhoan);
  useEffect(() => {
    setIsMenuOpen(false);
  }, [pathname]);
  useEffect(() => {
    function closeMenuOnEscape(event) {
      if (event.key === 'Escape') setIsMenuOpen(false);
    }
    window.addEventListener('keydown', closeMenuOnEscape);
    return () => window.removeEventListener('keydown', closeMenuOnEscape);
  }, []);
  function handleStudentChange(event) {
    try {
      selectStudent(event.target.value);
    } catch (error) {
      notify(error.message);
    }
  }
  async function handleDataRefresh() {
    try {
      await refreshData();
      notify('Đã cập nhật thông tin mới nhất.');
    } catch (error) {
      notify(error.message);
    }
  }
  return (
    <div className="app-shell sp-shell">
      {isMenuOpen && (
        <button
          className="sp-menu-backdrop"
          aria-label="Đóng menu điều hướng"
          onClick={() => setIsMenuOpen(false)}
        />
      )}
      <Sidebar isOpen={isMenuOpen} />
      <div className="app-body">
        <header className="header sp-header">
          <button
            type="button"
            className="sp-menu-button"
            aria-label={isMenuOpen ? 'Đóng menu' : 'Mở menu'}
            aria-expanded={isMenuOpen}
            onClick={() => setIsMenuOpen((value) => !value)}
          >
            {isMenuOpen ? <X size={21} /> : <Menu size={21} />}
          </button>
          <div className="sp-header-title">
            <div className="sp-title-line">
              <h1>{pageInfo.title}</h1>
            </div>
            <p>{pageInfo.description}</p>
          </div>
          <div className="header__right">
            <button type="button" className="sp-menu-button" style={{ display: 'inline-flex' }} aria-label="Làm mới thông tin" title="Làm mới thông tin" onClick={handleDataRefresh}>
              <RotateCcw size={18} />
            </button>
            <GlobalSearch />
            <NotificationMenu />
            <AccountMenu onChangePassword={() => setPasswordOpen(true)} />
          </div>
        </header>
        <main className="app-main">
          <div className="sp-student-bar">
            <div className="sp-student-identity">
              <span className="sp-student-avatar">{student.ten.split(' ').at(-1).charAt(0)}</span>
              <div>
                <strong>Đang xem hồ sơ học viên: {student.ten}</strong>
                <small>
                  {enrolledCourses.map((course) => course.ten).join(', ') || 'Chưa có lớp đang học'}{' '}
                  · Mã HV: {student.maSo}
                </small>
              </div>
            </div>
            {data.hocVien.length > 1 && <label className="sp-student-picker">
              Đổi học viên
              <select aria-label="Đổi học viên" value={student.ma} onChange={handleStudentChange}>
                {data.hocVien.map((student) => (
                  <option value={student.ma} key={student.ma}>
                    {student.ten}
                  </option>
                ))}
              </select>
            </label>}
          </div>
          <Outlet />
        </main>
      </div>
      {passwordOpen && <PasswordDialog onClose={() => setPasswordOpen(false)} notify={notify} />}
      {toastMessage && <Toast key={toastMessage} message={toastMessage} onDone={clearToast} />}
    </div>
  );
}

export default function StudentParentLayout() {
  return (
    <StudentParentProvider>
      <StudentShell />
    </StudentParentProvider>
  );
}
