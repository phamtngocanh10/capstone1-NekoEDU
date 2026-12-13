import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { GraduationCap, RotateCcw } from 'lucide-react';
import { studentPortalApi } from '../../../api/studentPortal';
import { getEnrolledCourses, getInvoices, getNotifications } from '../data/xuLyDuLieu';
import { useLanguage as useUiLanguage } from "../../../i18n/LanguageContext";


const StudentParentContext = createContext(null);
const message = (error) => error.response?.data?.message || error.message || 'Không thể tải dữ liệu. Vui lòng thử lại.';

export function StudentPortalStatus({ loading = false, title, description, onRetry }) {
  const { t: uiT } = useUiLanguage()

  return (
    <main className="sp-access-state">
      <section className="sp-access-card" aria-busy={loading}>
        <div className="sp-access-brand"><GraduationCap size={25} aria-hidden="true" /><strong>NEKO EDU</strong></div>
        <div role={loading ? 'status' : 'alert'}>
          <h1>{loading ? uiT("Đang tải thông tin học viên") : title}</h1>
          <p>{loading ? uiT("Vui lòng chờ trong giây lát.") : description}</p>
        </div>
        <div className="sp-access-actions">
          <button type="button" className="u-btn u-btn--primary" onClick={onRetry} disabled={loading}>
            <RotateCcw size={16} aria-hidden="true" />{loading ? uiT("Đang tải…") : uiT("Thử lại")}
          </button>
          <a href="/login">{uiT("Về đăng nhập")}</a>
        </div>
      </section>
    </main>
  );
}

export function StudentParentProvider({ children }) {
  const { t: uiT } = useUiLanguage()

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [toastMessage, setToastMessage] = useState('');
  const selected = useRef(null);
  const sequence = useRef(0);
  const mounted = useRef(false);
  const retryPending = useRef(false);
  const initialRequest = useRef(null);
  const notify = useCallback((value) => setToastMessage(String(value)), []);
  const clearToast = useCallback(() => setToastMessage(''), []);

  const loadData = useCallback(async (request) => {
    const ticket = ++sequence.current;
    if (mounted.current) setLoading(true);
    try {
      const result = await request;
      if (!mounted.current || ticket !== sequence.current) return;
      const id = result.hocVien.some((item) => item.ma === selected.current)
        ? selected.current : result.hocVien[0]?.ma ?? null;
      selected.current = id;
      setData({ ...result, maHocVien: id });
      setError('');
    } catch (failure) {
      if (mounted.current && ticket === sequence.current) setError(message(failure));
      throw failure;
    } finally {
      if (mounted.current && ticket === sequence.current) setLoading(false);
    }
  }, []);
  // Only the mount effect reuses its request. Explicit refreshes always read again.
  const refreshData = useCallback(() => loadData(studentPortalApi.bootstrap()), [loadData]);

  useEffect(() => {
    mounted.current = true;
    initialRequest.current ??= studentPortalApi.bootstrap();
    loadData(initialRequest.current).catch(() => {});
    return () => { mounted.current = false; sequence.current += 1; };
  }, [loadData]);

  const runMutation = useCallback(async (operation) => {
    let result;
    try { result = await operation(); }
    catch (failure) { throw new Error(message(failure)); }
    try { await refreshData(); }
    catch { notify('Đã lưu yêu cầu. Hãy tải lại để xem dữ liệu mới nhất.'); }
    return result;
  }, [refreshData, notify]);

  const selectStudent = useCallback((id) => {
    setData((current) => {
      if (!current.hocVien.some((item) => item.ma === id)) return current;
      selected.current = id;
      return { ...current, maHocVien: id };
    });
  }, []);
  const registerCourse = useCallback((payload) => runMutation(() => studentPortalApi.register(payload)), [runMutation]);
  const payInvoice = useCallback((id, phuongThuc, requestKey, reference = '', proof) => runMutation(() =>
    studentPortalApi.requestPayment(id, { maHocVien: selected.current, phuongThuc, requestKey, reference,
      ...(phuongThuc === 'chuyenKhoan' && proof ? { proof } : {}) })), [runMutation]);
  const markNotificationRead = useCallback((id, isRead = true) => runMutation(() =>
    studentPortalApi.readNotification(id, isRead)), [runMutation]);
  const markAllNotificationsRead = useCallback(() => runMutation(() => studentPortalApi.readAllNotifications()), [runMutation]);
  const sendNotificationFeedback = useCallback(({ maThongBao, noiDung }) => runMutation(() =>
    studentPortalApi.reply(maThongBao, { maHocVien: selected.current, noiDung })), [runMutation]);
  const submitCourseReview = useCallback((payload) => runMutation(() =>
    studentPortalApi.review({ ...payload, maHocVien: selected.current })), [runMutation]);
  const submitLeaveRequest = useCallback((payload) => runMutation(() =>
    studentPortalApi.leaveRequest({ ...payload, maHocVien: selected.current })), [runMutation]);
  const submitFeedback = useCallback((payload) => runMutation(() =>
    studentPortalApi.feedback({ ...payload, maHocVien: selected.current })), [runMutation]);
  const saveProfile = useCallback((payload) => runMutation(() => studentPortalApi.profile(payload)), [runMutation]);

  const student = data?.hocVien.find((item) => item.ma === data.maHocVien);
  const retry = async () => {
    if (retryPending.current) return;
    retryPending.current = true;
    try { await refreshData(); }
    catch { /* The provider shows the latest error and keeps the retry available. */ }
    finally { retryPending.current = false; }
  };
  const context = { data, student, loading, error, refreshData,
    enrolledCourses: student ? getEnrolledCourses(data, student.ma) : [],
    invoices: student ? getInvoices(data, student.ma) : [],
    notifications: student ? getNotifications(data, student.ma) : [],
    selectStudent, notify, toastMessage, clearToast, registerCourse, payInvoice,
    markNotificationRead, markAllNotificationsRead, sendNotificationFeedback, submitCourseReview,
    submitLeaveRequest, submitFeedback, saveProfile };
  return (
    <StudentParentContext.Provider value={context}>
      {!data ? <StudentPortalStatus loading={loading} title={uiT("Chưa tải được thông tin học viên")} description={uiT(error)} onRetry={retry} />
        : !student ? <StudentPortalStatus loading={loading} title={uiT("Chưa liên kết hồ sơ học viên")}
          description={uiT("Vui lòng liên hệ trung tâm để liên kết hồ sơ với tài khoản của bạn.")} onRetry={retry} />
          : <>{error && <div className="sp-note" role="alert">{uiT(error)} <button type="button" onClick={retry} disabled={loading}>{loading ? uiT("Đang tải…") : uiT("Tải lại")}</button></div>}{children}</>}
    </StudentParentContext.Provider>
  );
}

export function useStudentParent() {
  const context = useContext(StudentParentContext);
  if (!context) throw new Error('useStudentParent must be used within StudentParentProvider.');
  return context;
}
