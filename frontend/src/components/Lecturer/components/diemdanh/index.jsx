import { useEffect, useState } from 'react';
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { History, Save } from 'lucide-react';
import { BackLink, Btn, Card, Dialog, MiniStat, Pills } from '../../../../common/ui/index';
import { useGiangVien, useTieuDeTrang } from '../../layout/ngucanh';
import { markAttended } from '../../../Manager/components/LichPhanCong/store';
import { TODAY_ISO } from '../../../Manager/components/LichPhanCong/data';
import { apiGiangVien } from '../../../../api/giangvien';
import { useLopGiangDay } from '../../layout/dulieulophoc';
import {
  ChonLop,
  LoiDuLieu,
  DangTai,
  HocVien,
  TimKiem,
  BangDuLieu,
  khopTimKiem,
  useDuLieu,
  ngayHocKeTiep,
} from '../dungchung/dungchung';
import '../../../../styles/giangvien.css';
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


const ATTENDANCE_OPTIONS = [
  { value: 'present', label: 'Có mặt' },
  { value: 'late', label: 'Đi trễ' },
  { value: 'excused', label: 'Vắng có phép' },
  { value: 'absent', label: 'Vắng không phép' },
];

const STATUS_BADGE = {
  present: { short: 'CM', label: 'Có mặt' },
  late: { short: 'Trễ', label: 'Đi trễ' },
  excused: { short: 'CP', label: 'Vắng có phép' },
  absent: { short: 'KP', label: 'Vắng không phép' },
};

const SQL_STATUS_LABEL = {
  PRESENT: 'Có mặt',
  EXCUSED_ABSENCE: 'Vắng có phép',
  UNEXCUSED_ABSENCE: 'Vắng không phép',
};

const LECTURER_TABS = [
  { value: 'session', label: 'Điểm danh buổi học' },
  { value: 'history', label: 'Lịch sử điểm danh lớp' },
];

function formatDateTime(value) {
  if (!value) return '—';
  const dt = new Date(value);
  if (Number.isNaN(dt.getTime())) return String(value);
  return dt.toLocaleString('vi-VN', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export default function DiemDanhGiangVien({ manager = false }) {
  const { t: uiT } = useUiLanguage()

  useTieuDeTrang(uiT("Điểm danh"), uiT("Đánh dấu điểm danh thủ công và theo dõi lịch sử chuyên cần theo buổi học"));
  const lecturerClasses = useLopGiangDay();
  const { sessionId } = useParams();
  const [params] = useSearchParams();
  const { state } = useLocation();
  const navigate = useNavigate();
  const { notify } = useGiangVien();

  const [tab, setTab] = useState('session');
  const [records, setRecords] = useState({});
  const [search, setSearch] = useState('');
  const [editReason, setEditReason] = useState('');
  const [error, setError] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [hasChanges, setHasChanges] = useState(false);
  const [historyModal, setHistoryModal] = useState(null);

  // Manager mở buổi học từ lịch; giảng viên chọn lớp và ngày trên trang.
  const managerRequest = useDuLieu(async () => manager
    ? { lesson: await apiGiangVien.session(sessionId), classes: await apiGiangVien.classes() }
    : { lesson: null, classes: [] }, [manager, sessionId]);
  const managerLesson = managerRequest.data?.lesson;
  const lessonDate = managerLesson?.iso;
  const classId = manager ? managerLesson?.classId : params.get('classId') || lecturerClasses[0]?.id;
  const classes = manager ? managerRequest.data?.classes ?? [] : lecturerClasses;
  const selectedClass = classes.find(item => item.id === classId);
  const date = manager ? lessonDate : params.get('date') || selectedClass?.nextSessionDate || ngayHocKeTiep(selectedClass, TODAY_ISO);

  async function loadAttendance() {
    if (manager && !managerLesson) return null;
    if (!manager && selectedClass?.canTakeAttendance === false) throw new Error('Giảng viên phụ trách lớp thực hiện điểm danh. Bạn có thể xem danh sách học viên trong mục Lớp học của tôi.');
    let session = managerLesson;
    if (!manager) {
      const sessions = await apiGiangVien.sessions(date);
      session = sessions.find(item => item.classId === classId);
    }
    if (!session) {
      throw new Error('Lớp không có buổi học trong ngày đã chọn. Hãy chọn ngày có lịch hoặc chuyển sang tab Lịch sử điểm danh lớp.');
    }
    const roster = await apiGiangVien.roster(classId, date);
    const saved = await apiGiangVien.attendance(session.id);
    return { session, roster, saved };
  }

  const remote = useDuLieu(loadAttendance, [classId, date, sessionId, manager, managerLesson]);
  const classHistory = useDuLieu(
    async () => (!manager && tab === 'history' && classId ? apiGiangVien.classAttendanceHistory(classId) : null),
    [manager, tab, classId],
  );
  const attendanceSessionId = remote.data?.session.id;
  const lesson = managerLesson ?? remote.data?.session;

  useEffect(() => {
    if (!remote.data) return;
    const initialRecords = {};
    for (const student of remote.data.roster) {
      const savedRecord = remote.data.saved?.records.find(record => record.studentId === student.id);
      initialRecords[student.id] = savedRecord ?? { studentId: student.id, status: '', note: '' };
    }
    setRecords(initialRecords);
    setHasChanges(false);
    setEditReason('');
    setError('');
  }, [remote.data]);

  useEffect(() => {
    function warnBeforeLeaving(event) {
      if (!hasChanges) return;
      event.preventDefault();
      event.returnValue = '';
    }
    window.addEventListener('beforeunload', warnBeforeLeaving);
    return () => window.removeEventListener('beforeunload', warnBeforeLeaving);
  }, [hasChanges]);

  async function openRowHistory(student, attId) {
    setHistoryModal({ student, loading: true, error: '', data: null });
    try {
      const data = await apiGiangVien.attendanceHistory(attId);
      setHistoryModal({ student, loading: false, error: '', data });
    } catch (err) {
      setHistoryModal({
        student,
        loading: false,
        error: err?.response?.data?.message || err.message || 'Không tải được lịch sử chỉnh sửa.',
        data: null,
      });
    }
  }

  function changeClass(nextClassId) {
    if (hasChanges && !window.confirm('Điểm danh chưa lưu. Bạn muốn đổi lớp?')) return;
    const nextClass = lecturerClasses.find(item => item.id === nextClassId);
    const nextDate = nextClass?.nextSessionDate || ngayHocKeTiep(nextClass, date);
    navigate(`/lecturer/diemdanh?classId=${nextClassId}&date=${nextDate}`);
  }

  function changeDate(event) {
    const nextDate = event.target.value;
    if (!nextDate) return;
    if (hasChanges && !window.confirm('Điểm danh chưa lưu. Bạn muốn đổi ngày?')) return;
    navigate(`/lecturer/diemdanh?classId=${classId}&date=${nextDate}`);
  }

  if (manager && !managerRequest.data) return <DangTai error={managerRequest.error} retry={managerRequest.reload} />;
  if (!selectedClass || (manager && !lesson)) {
    return <DangTai error={uiT("Không tìm thấy buổi học. Hãy quay lại lịch và chọn buổi học.")} />;
  }

  let backTo = '/lecturer/lichgiangday';
  if (manager) {
    backTo = state?.backTo || `/lichphancong/${date}?slot=${encodeURIComponent(lesson.slot)}`;
  }

  if (!manager && tab === 'history') {
    const historyData = classHistory.data;
    const historyStudents = (historyData?.students ?? []).filter(st => khopTimKiem(st, search));
    const historySessions = historyData?.sessions ?? [];
    return (
      <div className="u-page lc-page">
        <BackLink to={backTo}>{uiT("Quay lại lịch giảng dạy")}</BackLink>
        <div className="lc-toolbar">
          <Pills items={LECTURER_TABS} value={tab} onChange={setTab} large />
          <span className="u-grow" />
          <ChonLop value={classId} onChange={changeClass} classes={classes.filter(item => item.canTakeAttendance !== false)} />
        </div>
        <Card pad={false}>
          <div className="lc-toolbar lc-pad">
            <div className="u-grow">
              <h3>{uiT("Lịch sử điểm danh lớp")}{' '}{selectedClass.name}</h3>
              <p className="u-muted" style={{ fontSize: 12, marginTop: 4 }}>{uiT("Tổng hợp tối đa 20 buổi học gần nhất · CM: Có mặt · Trễ: Đi trễ · CP: Vắng có phép · KP: Vắng không phép")}</p>
            </div>
            <TimKiem value={search} onChange={setSearch} />
          </div>
          {!historyData && <DangTai error={classHistory.error} retry={classHistory.reload} />}
          {historyData && historySessions.length === 0 && (
            <p className="lc-empty">{uiT("Lớp chưa có buổi học nào đã diễn ra hoặc được điểm danh.")}</p>
          )}
          {historyData && historySessions.length > 0 && (
            <div className="lc-table-wrap">
              <table className="lc-table">
                <thead>
                  <tr>
                    <th>{uiT("Học viên")}</th>
                    <th>{uiT("Chuyên cần")}</th>
                    <th>{uiT("CM / Trễ / CP / KP")}</th>
                    {historySessions.map(s => (
                      <th key={s.id} title={`${s.date} (${s.time})`}>
                        <button
                          type="button"
                          className="lc-text-button"
                          style={{ fontWeight: 700 }}
                          onClick={() => {
                            setTab('session');
                            navigate(`/lecturer/diemdanh?classId=${classId}&date=${s.date}`);
                          }}
                        >
                          {uiT(s.label)}
                        </button>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {historyStudents.map(st => (
                    <tr key={st.id}>
                      <td><HocVien student={st} /></td>
                      <td><strong>{st.rate != null ? `${st.rate}%` : '—'}</strong></td>
                      <td>
                        <span className="u-muted">
                          {st.present} / {st.late} / {st.excused} / {st.absent}
                        </span>
                      </td>
                      {historySessions.map(s => {
                        const rec = st.records?.[s.id];
                        if (!rec) {
                          return <td key={s.id}><span className="lc-att-pill is-none">—</span></td>;
                        }
                        const badge = STATUS_BADGE[rec.status] || { short: rec.status, label: rec.status };
                        return (
                          <td key={s.id}>
                            <span
                              className={`lc-att-pill is-${rec.status}`}
                              title={`${badge.label}${rec.note ? ` · ${rec.note}` : ''}`}
                            >
                              {badge.short}
                            </span>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
              {historyStudents.length === 0 && <p className="lc-empty">{uiT("Không tìm thấy học viên phù hợp.")}</p>}
            </div>
          )}
        </Card>
      </div>
    );
  }

  if (!remote.data) {
    return (
      <div className="u-page lc-page">
        <BackLink to={manager ? '/lichphancong' : '/lecturer/lichgiangday'}>{uiT("Quay lại lịch giảng dạy")}</BackLink>
        {!manager && (
          <div className="lc-toolbar">
            <Pills items={LECTURER_TABS} value={tab} onChange={setTab} large />
            <ChonLop value={classId} onChange={changeClass} classes={classes.filter(item => item.canTakeAttendance !== false)} />
            <input
              aria-label={uiT("Ngày điểm danh")}
              className="lc-select"
              type="date"
              value={date}
              onChange={changeDate}
            />
          </div>
        )}
        <DangTai error={remote.error} retry={remote.reload} />
      </div>
    );
  }

  const { roster, saved } = remote.data;
  const filteredStudents = roster.filter(student => khopTimKiem(student, search));
  const isCancelled = lesson?.status === 'cancelled';
  const attendanceRecords = Object.values(records);
  const presentCount = attendanceRecords.filter(record => record.status === 'present').length;
  const lateCount = attendanceRecords.filter(record => record.status === 'late').length;
  const excusedCount = attendanceRecords.filter(record => record.status === 'excused').length;
  const absentCount = attendanceRecords.filter(record => record.status === 'absent').length;
  const unmarkedCount = roster.length - attendanceRecords.filter(record => record.status).length;

  let saveMessage = 'Chọn trạng thái cho từng học viên';
  if (hasChanges) saveMessage = uiT('Có thay đổi chưa lưu{0}', undefined, { 0: unmarkedCount > 0 ? uiT(' · Còn {0} chưa chọn', undefined, { 0: unmarkedCount }) : '' });
  else if (saved) saveMessage = 'Đã lưu điểm danh';

  function updateRecord(studentId, changes) {
    setRecords(currentRecords => ({
      ...currentRecords,
      [studentId]: { ...currentRecords[studentId], ...changes },
    }));
    setHasChanges(true);
  }

  function markAllPresent() {
    const nextRecords = {};
    for (const student of roster) {
      nextRecords[student.id] = { ...records[student.id], studentId: student.id, status: 'present' };
    }
    setRecords(nextRecords);
    setHasChanges(true);
  }

  async function saveAttendance() {
    if (roster.some(student => !records[student.id]?.status)) {
      setError('Vui lòng điểm danh đầy đủ học viên trước khi lưu.');
      return;
    }
    if (manager && saved && !editReason.trim()) {
      setError('Vui lòng nhập lý do chỉnh sửa điểm danh để lưu lịch sử kiểm soát.');
      return;
    }
    setIsSaving(true);
    setError('');
    try {
      const result = await apiGiangVien.saveAttendance(attendanceSessionId, {
        classId,
        date,
        reason: editReason.trim() || undefined,
        records: roster.map(student => records[student.id]),
      });
      if (manager) await markAttended();
      setHasChanges(false);
      setEditReason('');
      remote.setData({ ...remote.data, saved: result });
      notify('Đã lưu điểm danh');
    } catch (err) {
      setError(err?.response?.data?.message || err.message);
    } finally {
      setIsSaving(false);
    }
  }

  const tableHeadings = manager
    ? ['Học viên', 'Trạng thái điểm danh', 'Ghi chú', 'Lịch sử sửa']
    : ['Học viên', 'Trạng thái điểm danh', 'Ghi chú'];

  return (
    <div className="u-page lc-page">
      <BackLink to={backTo}>{uiT("Quay lại lịch giảng dạy")}</BackLink>
      {!manager && <Pills items={LECTURER_TABS} value={tab} onChange={setTab} large />}
      <Card>
        <div className="lc-toolbar">
          <div className="u-grow">
            <h2>{selectedClass.name}</h2>
            <p className="u-muted">
              {date.split('-').reverse().join('/')} · {lesson?.time ?? selectedClass.time ?? selectedClass.range}
              {' · '}{selectedClass.room} · {roster.length}{' '}{uiT("học viên")}</p>
          </div>
          {!manager && (
            <>
              <ChonLop value={classId} onChange={changeClass} classes={classes.filter(item => item.canTakeAttendance !== false)} />
              <input
                aria-label={uiT("Ngày điểm danh")}
                className="lc-select"
                type="date"
                value={date}
                onChange={changeDate}
              />
            </>
          )}
          <Btn icon={Save} disabled={isSaving || isCancelled} onClick={saveAttendance}>
            {isSaving ? uiT("Đang lưu…") : uiT("Lưu điểm danh")}
          </Btn>
        </div>
        {manager && saved && (
          <div style={{ marginTop: 14, paddingTop: 14, borderTop: '1px solid var(--border)', display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
            <label htmlFor="att-edit-reason" style={{ fontSize: 12.5, fontWeight: 600 }}>{uiT("Lý do chỉnh sửa điểm danh (bắt buộc khi sửa bản ghi đã lưu):")}</label>
            <input
              id="att-edit-reason"
              className="lc-input u-grow"
              style={{ minWidth: 260 }}
              maxLength={500}
              disabled={isCancelled}
              placeholder={uiT("VD: Phụ huynh bổ sung đơn xin phép nghỉ ốm...")}
              value={editReason}
              onChange={event => setEditReason(event.target.value)}
            />
          </div>
        )}
      </Card>
      <LoiDuLieu>{uiT(error)}</LoiDuLieu>
      <div className="lc-stats">
        <MiniStat label={uiT("Có mặt")} value={presentCount} tone="success" />
        <MiniStat label={uiT("Đi trễ")} value={lateCount} tone="warning" />
        <MiniStat label={uiT("Vắng có phép")} value={excusedCount} />
        <MiniStat label={uiT("Vắng không phép")} value={absentCount} tone="danger" />
      </div>
      <Card pad={false}>
        <div className="lc-toolbar lc-pad">
          <TimKiem value={search} onChange={setSearch} />
          <Btn variant="soft" disabled={isCancelled} onClick={markAllPresent}>{uiT("Tất cả có mặt")}</Btn>
          <span className="u-muted">{uiT(saveMessage)}</span>
        </div>
        <BangDuLieu headings={tableHeadings}>
          {filteredStudents.map(student => {
            const rec = records[student.id];
            return (
              <tr key={student.id}>
                <td><HocVien student={student} /></td>
                <td>
                  <div className="lc-attendance-options">
                    {ATTENDANCE_OPTIONS.map(option => {
                      const isSelected = rec?.status === option.value;
                      return (
                        <button
                          key={option.value}
                          type="button"
                          disabled={isCancelled}
                          aria-pressed={isSelected}
                          className={`lc-attendance-option is-${option.value} ${isSelected ? 'is-selected' : ''}`}
                          onClick={() => updateRecord(student.id, { status: option.value })}
                        >
                          {uiT(option.label)}
                        </button>
                      );
                    })}
                  </div>
                </td>
                <td>
                  <input
                    className="lc-input"
                    aria-label={uiT("Ghi chú {0}", undefined, { "0": student.name })}
                    value={rec?.note ?? ''}
                    onChange={event => updateRecord(student.id, { note: event.target.value })}
                    disabled={isCancelled}
                    placeholder={uiT("Thêm ghi chú…")}
                  />
                </td>
                {manager && (
                  <td>
                    {rec?.attendanceId ? (
                      <Btn
                        size="sm"
                        variant="soft"
                        icon={History}
                        onClick={() => openRowHistory(student, rec.attendanceId)}
                      >{uiT("Lịch sử sửa")}</Btn>
                    ) : (
                      <span className="u-muted" style={{ fontSize: 12 }}>{uiT("Chưa lưu")}</span>
                    )}
                  </td>
                )}
              </tr>
            );
          })}
        </BangDuLieu>
        {filteredStudents.length === 0 && <p className="lc-empty">{uiT("Không tìm thấy học viên.")}</p>}
      </Card>

      {historyModal && (
        <Dialog
          title={uiT("Lịch sử chỉnh sửa điểm danh — {0}", undefined, { "0": historyModal.student.name })}
          subtitle={uiT("Lớp {0} · Buổi {1}", undefined, { "0": selectedClass.name, "1": date.split('-').reverse().join('/') })}
          onClose={() => setHistoryModal(null)}
          size="md"
        >
          <div className="lc-dialog-body">
            {historyModal.loading && <p className="u-muted">{uiT("Đang tải lịch sử chỉnh sửa...")}</p>}
            {historyModal.error && <p className="lc-error">{historyModal.error}</p>}
            {!historyModal.loading && !historyModal.error && historyModal.data && (
              <>
                <p style={{ fontSize: 13 }}>{uiT("Trạng thái hiện tại:")}{' '}
                  <strong>{SQL_STATUS_LABEL[historyModal.data.current_status] || historyModal.data.current_status}</strong>
                  {historyModal.data.current_note ? uiT(" · Ghi chú: {0}", undefined, { "0": historyModal.data.current_note }) : ''}
                </p>
                {historyModal.data.items.length === 0 ? (
                  <p className="u-muted">{uiT("Bản ghi điểm danh này chưa có lần chỉnh sửa nào sau khi ghi nhận ban đầu.")}</p>
                ) : (
                  historyModal.data.items.map(item => (
                    <div key={item.id} className="lc-comment-preview">
                      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
                        <strong>
                          {SQL_STATUS_LABEL[item.old_status] || item.old_status} → {SQL_STATUS_LABEL[item.new_status] || item.new_status}
                        </strong>
                        <span className="u-muted" style={{ fontSize: 11.5 }}>{formatDateTime(item.changed_at)}</span>
                      </div>
                      <p style={{ marginTop: 4 }}>{uiT("Người sửa:")}{' '}<strong>{item.changed_by?.full_name || item.changed_by?.username || '—'}</strong>
                      </p>
                      <p style={{ marginTop: 2 }}>{uiT("Lý do:")}{' '}{item.reason}</p>
                      {(item.old_note || item.new_note) && (
                        <p className="u-muted" style={{ marginTop: 2, fontSize: 11.5 }}>{uiT("Ghi chú:")}{' '}{item.old_note || uiT("(trống)")} → {item.new_note || uiT("(trống)")}
                        </p>
                      )}
                    </div>
                  ))
                )}
              </>
            )}
          </div>
          <div className="lc-dialog-footer">
            <Btn variant="ghost" onClick={() => setHistoryModal(null)}>{uiT("Đóng")}</Btn>
          </div>
        </Dialog>
      )}
    </div>
  );
}
