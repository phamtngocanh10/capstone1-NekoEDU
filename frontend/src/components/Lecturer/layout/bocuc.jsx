import { useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { ManagerProvider } from '../../Manager/layout/ManagerContext';
import DoiMatKhau from '../../Manager/components/ThongTinCaNhan/ChangePasswordModal';
import ThongBaoNgan from '../../../common/Toast';
import { apiGiangVien } from '../../../api/giangvien';
import { useDuLieu, DangTai } from '../components/dungchung/dungchung';
import { CungCapLopHoc, useLopGiangDay } from './dulieulophoc';
import { useGiangVien } from './ngucanh';
import ThanhBen from './thanhben';
import TieuDe from './tieude';
import '../../../styles/giangvien.css';
import { useLanguage as useUiLanguage } from "../../../i18n/LanguageContext";


function KhungTrang() {
  const { t: uiT } = useUiLanguage()

  const classes = useLopGiangDay();
  const { pathname } = useLocation();
  const pageAvailable = classes.length > 0 || ['/lecturer/tongquan', '/lecturer/lichgiangday', '/lecturer/lophoc', '/lecturer/thongtincanhan', '/lecturer/bangcong'].includes(pathname);
  const [moMenu, setMoMenu] = useState(false);
  const { pwOpen, closePasswordModal, toast, clearToast } = useGiangVien();
  function dongMenu() {
    setMoMenu(false);
  }
  function batTatMenu() {
    setMoMenu(current => !current);
  }
  return (
    <div className="app-shell lc-shell">
      {moMenu && <button className="lc-nav-backdrop" aria-label={uiT("Đóng menu")} onClick={dongMenu} />}
      <ThanhBen dangMo={moMenu} dongMenu={dongMenu} />
      <div className="app-body">
        <TieuDe dangMo={moMenu} batTatMenu={batTatMenu} />
        <main className="app-main">{pageAvailable ? <Outlet /> : <section className="u-card u-card--pad"><p>{uiT("Bạn chưa được phân công lớp học nào. Các công việc của lớp sẽ xuất hiện sau khi quản lý xác nhận phân công.")}</p></section>}</main>
      </div>
      {pwOpen && <DoiMatKhau onClose={closePasswordModal} onChangePassword={apiGiangVien.changePassword} />}
      {toast && <ThongBaoNgan message={uiT(toast)} onDone={clearToast} />}
    </div>
  );
}

export default function BoCucGiangVien() {
  const { t: uiT } = useUiLanguage()

  const { data, error, reload } = useDuLieu(() => apiGiangVien.profile());
  if (!data) return <DangTai error={uiT(error)} retry={reload} />;
  return (
    <ManagerProvider initialUser={data}>
      <CungCapLopHoc><KhungTrang /></CungCapLopHoc>
    </ManagerProvider>
  );
}
