import { lazy, Suspense, useEffect } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import LoginPage from "../pages/LoginPage";
import PasswordRecoveryPage from "../pages/PasswordRecoveryPage";
import { getRoleHome, roleKey } from '../api/auth';
const AssistantLayout = lazy(() => import('../components/TeachingAssistant/layout/BoCucTroGiang'));
const AssistantLogout = lazy(() => import('../components/TeachingAssistant/layout/DangXuatTroGiang'));
const AssistantDashboard = lazy(() => import('../components/TeachingAssistant/components/TongQuan'));
const AssistantSchedule = lazy(() => import('../components/TeachingAssistant/components/LichHoTro'));
const AssistantClasses = lazy(() => import('../components/TeachingAssistant/components/LopDuocPhanCong'));
const AssistantAttendance = lazy(() => import('../components/TeachingAssistant/components/DiemDanhHoTro'));
const AssistantNotifications = lazy(() => import('../components/TeachingAssistant/components/ThongBao'));
const AssistantProfile = lazy(() => import('../components/TeachingAssistant/components/ThongTinCaNhan'));
const AssistantGrading = lazy(() => import('../components/TeachingAssistant/components/ChamDiem'));
const AssistantGradingRequests = lazy(() => import('../components/TeachingAssistant/components/ChamDiem/YeuCauCuaToi'));
const AssistantGradeDraft = lazy(() => import('../components/TeachingAssistant/components/ChamDiem/NhapDiem'));
const PersonalPayroll = lazy(() => import('../components/Staff/PersonalPayroll'));
const StudentParentLayout = lazy(() => import('../components/StudentParent/layout/BoCucHocVien'));
const StudentHome = lazy(() => import('../components/StudentParent/components/TrangChu'));
const StudentCourses = lazy(() => import('../components/StudentParent/components/KhoaHocCuaToi'));
const StudentCourseDetails = lazy(() => import('../components/StudentParent/components/KhoaHocCuaToi/ChiTietKhoaHoc'));
const StudentSchedule = lazy(() => import('../components/StudentParent/components/LichHoc'));
const StudentMaterials = lazy(() => import('../components/StudentParent/components/TaiLieu'));
const StudentResults = lazy(() => import('../components/StudentParent/components/DiemDanhKetQua'));
const StudentResultDetails = lazy(() => import('../components/StudentParent/components/DiemDanhKetQua/ChiTietKetQua'));
const StudentInvoices = lazy(() => import('../components/StudentParent/components/HocPhiHoaDon'));
const StudentInvoiceDetails = lazy(() => import('../components/StudentParent/components/HocPhiHoaDon/ChiTietHoaDon'));
const StudentNotifications = lazy(() => import('../components/StudentParent/components/ThongBao'));
const StudentNotificationDetails = lazy(() => import('../components/StudentParent/components/ThongBao/ChiTietThongBao'));
const StudentNotificationReply = lazy(() => import('../components/StudentParent/components/ThongBao/PhanHoiThongBao'));
const StudentReviews = lazy(() => import('../components/StudentParent/components/PhanHoiDanhGia'));
const StudentProfile = lazy(() => import('../components/StudentParent/components/ThongTinCaNhan'));
const BoCucGiangVien = lazy(
  () => import("../components/Lecturer/layout/bocuc"),
);
const TongQuanGiangVien = lazy(
  () => import("../components/Lecturer/components/tongquan"),
);
const LichGiangDay = lazy(
  () => import("../components/Lecturer/components/lichgiangday"),
);
const LopHocGiangVien = lazy(
  () => import("../components/Lecturer/components/lophoc"),
);
const DanhSachHocVien = lazy(() =>
  import("../components/Lecturer/components/lophoc").then((module) => ({
    default: module.DanhSachHocVien,
  })),
);
const DiemDanhGiangVien = lazy(
  () => import("../components/Lecturer/components/diemdanh"),
);
const BangDiemGiangVien = lazy(
  () => import("../components/Lecturer/components/bangdiem"),
);
const NhapDiemGiangVien = lazy(() =>
  import("../components/Lecturer/components/bangdiem").then((module) => ({
    default: module.NhapDiem,
  })),
);
const TaiLieuGiangVien = lazy(
  () => import("../components/Lecturer/components/tailieuhoctap"),
);
const ChiTietTaiLieu = lazy(() =>
  import("../components/Lecturer/components/tailieuhoctap").then((module) => ({
    default: module.ChiTietTaiLieu,
  })),
);
const NhanXetGiangVien = lazy(
  () => import("../components/Lecturer/components/nhanxethocvien"),
);
const TroGiangGiangVien = lazy(
  () => import("../components/Lecturer/components/trogiang"),
);
const DuyetDiemTroGiang = lazy(() =>
  import("../components/Lecturer/components/trogiang").then((module) => ({
    default: module.DuyetDiemTroGiang,
  })),
);
const ThongTinGiangVien = lazy(
  () => import("../components/Lecturer/components/thongtincanhan"),
);

// Manager
import ManagerLayout from "../components/Manager/layout/ManagerLayout";
import TongQuan from "../components/Manager/components/TongQuan";
import HocVien from "../components/Manager/components/HocVien";
import HoSoHocVien from "../components/Manager/components/HocVien/HoSoHocVien";
import KhoaHoc from "../components/Manager/components/KhoaHoc";
import DanhSachLop from "../components/Manager/components/KhoaHoc/DanhSachLop";
import ChiTietLop from "../components/Manager/components/KhoaHoc/ChiTietLop";
import LichPhanCong from "../components/Manager/components/LichPhanCong";
import ChiTietKhungGio from "../components/Manager/components/LichPhanCong/ChiTietKhungGio";
import GiangVien from "../components/Manager/components/GiangVien";
import HoSoGiangVien from "../components/Manager/components/GiangVien/HoSoGiangVien";
import LichDayGiangVien from "../components/Manager/components/GiangVien/LichDayGiangVien";
import DiemDanh from "../components/Manager/components/DiemDanh"; // trang "Điểm số"
import DiemKhoaHoc from "../components/Manager/components/DiemDanh/DiemKhoaHoc";
import BangDiemLop from "../components/Manager/components/DiemDanh/BangDiemLop";
import NhapDiem from "../components/Manager/components/DiemDanh/NhapDiem";
import HocPhi from "../components/Manager/components/HocPhi";
const PaymentRequests = lazy(() => import('../components/Manager/components/HocPhi/PaymentRequests'));
import NguyCo from "../components/Manager/components/HocPhi/NguyCo";
import DuyetThongBao from "../components/Manager/components/HocPhi/DuyetThongBao";
import LichSuThanhToan from "../components/Manager/components/HocPhi/LichSuThanhToan";
import ThuChi from "../components/Manager/components/ThuChi";
import ThongBao from "../components/Manager/components/ThongBao";
import SoanThongBao from "../components/Manager/components/ThongBao/SoanThongBao";
import ChiTietThongBao from "../components/Manager/components/ThongBao/ChiTietThongBao";
import TuyenSinh from "../components/Manager/components/TuyenSinh";
import BaoCao from "../components/Manager/components/BaoCao";
import DonTu from "../components/Manager/components/DonTu";
import HocLieu from "../components/Manager/components/HocLieu";
import PhanQuyen from "../components/Manager/components/PhanQuyen";
import ThongTinCaNhan from "../components/Manager/components/ThongTinCaNhan";
import { useLanguage as useUiLanguage } from "../i18n/LanguageContext";


// Cuộn lên đầu trang mỗi khi đổi đường dẫn (trang chi tiết mở từ danh sách dài)
function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  return null;
}

function BaoVeVaiTro({ role, children }) {
  let account = null;
  try {
    account = JSON.parse(localStorage.getItem("neko-auth-user"));
  } catch {
    /* Chuyển về đăng nhập nếu phiên không hợp lệ. */
  }
  const vaiTro = roleKey(account?.role);
  const homePage = getRoleHome(account?.role);
  if (!localStorage.getItem('access_token') || !account || !homePage) {
    return <Navigate to="/login" replace />;
  }
  if (vaiTro !== roleKey(role)) {
    return <Navigate to={homePage} replace />;
  }
  return children;
}

function StudentEntry() {
  const { search } = useLocation();
  const query = new URLSearchParams(search);
  const tab = query.get('tab');
  const notice = query.get('notification');
  const target = tab === 'thongbao' ? `/student/thongbao${notice ? `/${encodeURIComponent(notice)}` : ''}`
    : tab === 'hocphi' ? '/student/hocphi' : tab === 'hoctap' ? '/student/lichhoc' : '/student/trangchu';
  return <Navigate to={target} replace />;
}

export default function AppRouter() {
  const { t: uiT } = useUiLanguage()

  return (
    <>
      <ScrollToTop />
      <Suspense
        fallback={
          <p className="lc-pad" role="status">{uiT("Đang tải giao diện…")}</p>
        }
      >
        <Routes>
          <Route path="/" element={<Navigate to="/login" replace />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/quenmatkhau" element={<PasswordRecoveryPage />} />
          <Route
            path="/datlaimatkhau"
            element={<PasswordRecoveryPage key="reset" reset />}
          />
          <Route path="/dangky" element={<Navigate to="/login" replace />} />
          <Route path="/assistant" element={<BaoVeVaiTro role="Teaching Assistant"><AssistantLayout /></BaoVeVaiTro>}>
            <Route index element={<Navigate to="tongquan" replace />} />
            <Route path="tongquan" element={<AssistantDashboard />} />
            <Route path="lichhotro" element={<AssistantSchedule />} />
            <Route path="lophoc" element={<AssistantClasses />} />
            <Route path="lophoc/:classId" element={<AssistantClasses />} />
            <Route path="diemdanh" element={<AssistantAttendance />} />
            <Route path="chamdiem" element={<AssistantGrading />} />
            <Route path="chamdiem/yeucau" element={<AssistantGradingRequests />} />
            <Route path="chamdiem/nhap/:grantId" element={<AssistantGradeDraft />} />
            <Route path="thongbao" element={<AssistantNotifications />} />
            <Route path="thongtincanhan" element={<AssistantProfile />} />
            <Route path="bangcong" element={<PersonalPayroll />} />
            <Route path="dangxuat" element={<AssistantLogout />} />
            <Route path="*" element={<Navigate to="/assistant/tongquan" replace />} />
          </Route>
          <Route path="/student" element={<BaoVeVaiTro role="StudentParent"><StudentParentLayout /></BaoVeVaiTro>}>
            <Route index element={<StudentEntry />} />
            <Route path="trangchu" element={<StudentHome />} />
            <Route path="khoahoc" element={<StudentCourses />} />
            <Route path="khoahoc/:maKhoa" element={<StudentCourseDetails />} />
            <Route path="lichhoc" element={<StudentSchedule />} />
            <Route path="tailieu" element={<StudentMaterials />} />
            <Route path="ketqua" element={<StudentResults />} />
            <Route path="ketqua/:maKetQua" element={<StudentResultDetails />} />
            <Route path="hocphi" element={<StudentInvoices />} />
            <Route path="hocphi/:maHoaDon" element={<StudentInvoiceDetails />} />
            <Route path="thongbao" element={<StudentNotifications />} />
            <Route path="thongbao/:maThongBao" element={<StudentNotificationDetails />} />
            <Route path="thongbao/:maThongBao/phanhoi" element={<StudentNotificationReply />} />
            <Route path="danhgia" element={<StudentReviews />} />
            <Route path="thongtincanhan" element={<StudentProfile />} />
            <Route path="*" element={<Navigate to="/student/trangchu" replace />} />
          </Route>
          <Route
            path="/lecturer"
            element={
              <BaoVeVaiTro role="Lecturer">
                <BoCucGiangVien />
              </BaoVeVaiTro>
            }
          >
            <Route index element={<Navigate to="tongquan" replace />} />
            <Route path="tongquan" element={<TongQuanGiangVien />} />
            <Route path="thongtincanhan" element={<ThongTinGiangVien />} />
            <Route path="bangcong" element={<PersonalPayroll />} />
            <Route path="lichgiangday" element={<LichGiangDay />} />
            <Route path="lophoc" element={<LopHocGiangVien />} />
            <Route path="lophoc/:classId" element={<DanhSachHocVien />} />
            <Route path="diemdanh" element={<DiemDanhGiangVien />} />
            <Route path="bangdiem" element={<BangDiemGiangVien />} />
            <Route path="bangdiem/nhap" element={<NhapDiemGiangVien />} />
            <Route
              path="bangdiem/xem"
              element={<NhapDiemGiangVien readonly />}
            />
            <Route path="tailieu" element={<TaiLieuGiangVien />} />
            <Route path="tailieu/:documentId" element={<ChiTietTaiLieu />} />
            <Route path="nhanxet" element={<NhanXetGiangVien />} />
            <Route path="trogiang" element={<TroGiangGiangVien />} />
            <Route
              path="trogiang/yeucau"
              element={<TroGiangGiangVien requests />}
            />
            <Route
              path="trogiang/duyet/:assistantId"
              element={<DuyetDiemTroGiang />}
            />
            <Route path="*" element={<Navigate to="/lecturer/tongquan" replace />} />
          </Route>

          {/* Manager — trang con nằm dưới đường dẫn của mục sidebar tương ứng nên sidebar luôn sáng đúng mục */}
          <Route
            element={
              <BaoVeVaiTro role="Manager">
                <ManagerLayout />
              </BaoVeVaiTro>
            }
          >
            <Route path="/tongquan" element={<TongQuan />} />

            <Route path="/hocvien" element={<HocVien />} />
            <Route path="/hocvien/:studentId" element={<HoSoHocVien />} />

            <Route path="/khoahoc" element={<KhoaHoc />} />
            <Route path="/khoahoc/:courseId" element={<DanhSachLop />} />
            <Route
              path="/khoahoc/:courseId/lop/:classId"
              element={<ChiTietLop />}
            />

            <Route path="/lichphancong" element={<LichPhanCong />} />
            <Route
              path="/lichphancong/diemdanh/:sessionId"
              element={<DiemDanhGiangVien manager />}
            />
            <Route path="/lichphancong/:date" element={<ChiTietKhungGio />} />

            <Route path="/giangvien" element={<GiangVien />} />
            <Route path="/giangvien/:lecturerId" element={<HoSoGiangVien />} />
            <Route
              path="/giangvien/:lecturerId/lich"
              element={<LichDayGiangVien />}
            />

            <Route path="/diemdanh" element={<DiemDanh />} />
            <Route
              path="/diemdanh/khoahoc/:courseId"
              element={<DiemKhoaHoc />}
            />
            <Route path="/diemdanh/lop/:classId" element={<BangDiemLop />} />
            <Route path="/diemdanh/nhap-diem" element={<NhapDiem />} />

            <Route path="/hocphi" element={<HocPhi />} />
            <Route path="/hocphi/xac-nhan-thanh-toan" element={<PaymentRequests />} />
            <Route path="/hocphi/nguy-co" element={<NguyCo />} />
            <Route path="/hocphi/duyet-thong-bao" element={<DuyetThongBao />} />
            <Route path="/hocphi/lich-su" element={<LichSuThanhToan />} />

            <Route path="/thuchi" element={<ThuChi />} />

            <Route path="/thongbao" element={<ThongBao />} />
            <Route path="/thongbao/soan" element={<SoanThongBao />} />
            <Route path="/thongbao/:id" element={<ChiTietThongBao />} />

            <Route path="/tuyensinh/:tab?" element={<TuyenSinh />} />
            <Route path="/dontu" element={<DonTu />} />
            <Route path="/hoclieu" element={<HocLieu />} />
            <Route path="/baocao" element={<BaoCao />} />
            <Route path="/phanquyen/:tab?" element={<PhanQuyen />} />

            <Route path="/thongtincanhan" element={<ThongTinCaNhan />} />
          </Route>

          <Route path="*" element={<Navigate to="/login" replace />} />
        </Routes>
      </Suspense>
    </>
  );
}
