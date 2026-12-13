import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  GraduationCap,
  Mail,
  Lock,
  ShieldCheck,
  RotateCcw,
  BookOpen,
  ClipboardCheck,
  User,
} from "lucide-react";
import Button from "../common/Button";
import Input from "../common/Input";
import { getRoleHome, login } from '../api/auth';
import LanguageToggle from '../i18n/LanguageToggle';
import { useLanguage as useUiLanguage } from "../i18n/LanguageContext";


const ROLES = [
  { icon: ShieldCheck, name: "Manager", desc: "Toàn quyền vận hành" },
  { icon: BookOpen, name: "roles.teacher", desc: "Giảng dạy và chấm điểm" },
  { icon: ClipboardCheck, name: "Teaching Assistant", desc: "Hỗ trợ lớp học và điểm danh" },
  { icon: User, name: "Student / Parent", desc: "Học viên và phụ huynh" },
];

const newCaptcha = () => Math.random().toString(36).slice(2, 7).toUpperCase();

function getRememberedUsername() {
  try {
    return localStorage.getItem("neko-login-username") || "";
  } catch {
    return "";
  }
}

export default function LoginPage() {
  const { t: uiT } = useUiLanguage()

  const navigate = useNavigate();
  const [captcha, setCaptcha] = useState(newCaptcha);
  const [taiKhoan, setTaiKhoan] = useState(getRememberedUsername);
  const [matKhau, setMatKhau] = useState("");
  const [maXacNhan, setMaXacNhan] = useState("");
  const [ghiNho, setGhiNho] = useState(true);
  const [dangGui, setDangGui] = useState(false);
  const [loi, setLoi] = useState("");

  function refreshCaptcha() {
    setCaptcha(newCaptcha());
    setMaXacNhan("");
    setLoi("");
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setLoi("");
    if (maXacNhan.trim().toUpperCase() !== captcha) {
      setLoi("Mã xác nhận chưa đúng. Vui lòng kiểm tra lại.");
      return;
    }
    setDangGui(true);
    try {
      const username = taiKhoan.trim();
      const ketQua = await login({
        username,
        password: matKhau,
        captcha: maXacNhan.trim(),
      });
      const home = getRoleHome(ketQua.user?.role);
      if (!home) {
        throw new Error("Tài khoản chưa được cấp quyền truy cập giao diện này.");
      }
      const user = ketQua.user;
      localStorage.setItem("neko-auth-user", JSON.stringify(user));
      if (ketQua.access_token) {
        localStorage.setItem("access_token", ketQua.access_token);
      } else {
        localStorage.removeItem("access_token");
      }
      if (ghiNho) {
        localStorage.setItem("neko-login-username", username);
      } else {
        localStorage.removeItem("neko-login-username");
      }
      navigate(home, { replace: true });
    } catch (err) {
      setLoi(err.response?.data?.message ?? err.message ?? "Không thể đăng nhập. Vui lòng thử lại.");
    } finally {
      setDangGui(false);
    }
  }

  return (
    <div className="login">
      <LanguageToggle />
      <section className="login__hero">
        <div className="login__brand">
          <span className="logo logo--white">
            <GraduationCap size={20} />
          </span>
          <div>
            <strong>NEKO EDU</strong>
            <small>Smart English Center Management Platform</small>
          </div>
        </div>

        <h1>{uiT("Vận hành trung tâm Anh ngữ, gọn trong một nền tảng duy nhất.")}</h1>
        <p>{uiT("Tuyển sinh, lớp học, điểm danh, học phí và báo cáo được kết nối trong cùng một hệ thống")}{" "}
        </p>

        <div className="roles">
          {ROLES.map(({ icon: Icon, name, desc }) => (
            <div className="role" key={name}>
              <span className="role__icon">
                <Icon size={16} />
              </span>
              <div>
                <strong>{uiT(name)}</strong>
                <small>{uiT(desc)}</small>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="login__panel">
        <form className="login__form" onSubmit={handleSubmit}>
          <h2>{uiT("Đăng nhập")}</h2>
          <p className="login__sub">{uiT("Nhập thông tin tài khoản để truy cập NEKO EDU")}</p>

          <Input
            label={uiT("Tài khoản")}
            icon={Mail}
            placeholder={uiT("Nhập tài khoản hoặc email")}
            name="username"
            autoComplete="username"
            required
            value={taiKhoan}
            onChange={(event) => setTaiKhoan(event.target.value)}
          />
          <Input
            label={uiT("Mật khẩu")}
            icon={Lock}
            type="password"
            placeholder="••••••••"
            name="password"
            autoComplete="current-password"
            required
            value={matKhau}
            onChange={(event) => setMatKhau(event.target.value)}
          />

          <div>
            <span className="field__label">{uiT("Mã xác nhận")}</span>
            <div className="captcha">
              <div className="captcha__code" aria-label={uiT("Mã xác nhận")}>
                {[...captcha].map((character, index) => (
                  <span key={index}>{character}</span>
                ))}
              </div>
              <button
                type="button"
                className="captcha__refresh"
                onClick={refreshCaptcha}
                aria-label={uiT("Đổi mã khác")}
              >
                <RotateCcw size={20} />
              </button>
            </div>
          </div>
          <Input
            id="login-captcha"
            name="captcha"
            icon={ShieldCheck}
            aria-label={uiT("Nhập mã xác nhận")}
            placeholder={uiT("Nhập mã xác nhận ở trên")}
            required
            autoComplete="off"
            maxLength={5}
            value={maXacNhan}
            onChange={(event) => setMaXacNhan(event.target.value)}
          />

          <div className="login__row">
            <label className="check">
              <input id="login-remember" name="remember" type="checkbox" checked={ghiNho} onChange={(event) => setGhiNho(event.target.checked)} />{' '}{uiT("Ghi nhớ tài khoản")}</label>
            <Link to="/quenmatkhau">{uiT("Quên mật khẩu?")}</Link>
          </div>

          {loi && <p className="login__error" role="alert">{uiT(loi)}</p>}
          <Button type="submit" block disabled={dangGui}>
            {dangGui ? uiT("Đang đăng nhập…") : uiT("Đăng nhập")}
          </Button>
        </form>
      </section>
    </div>
  );
}
