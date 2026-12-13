import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { BackLink, Btn, Card, Chip, Dialog, MiniStat } from '../../../../common/ui/index';
import { useGiangVien, useTieuDeTrang } from '../../layout/ngucanh';
import { apiGiangVien } from '../../../../api/giangvien';
import { useLopGiangDay } from '../../layout/dulieulophoc';
import { ChonLop, LoiDuLieu, DangTai, HocVien, BangDuLieu, useDuLieu } from '../dungchung/dungchung';
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


const PERMISSIONS = [
  ['attendance', 'Điểm danh hỗ trợ'],
  ['roster', 'Xem danh sách học viên'],
  ['documents', 'Hỗ trợ học liệu'],
];

export function DuyetDiemTroGiang() {
  const { t: uiT } = useUiLanguage()

  useTieuDeTrang(uiT("Duyệt điểm trợ giảng"), uiT("Kiểm tra bảng điểm trước khi tiếp nhận"));
  const { assistantId } = useParams();
  const [params] = useSearchParams();
  const classId = params.get('classId');
  const navigate = useNavigate();
  const { notify } = useGiangVien();
  const remote = useDuLieu(() => apiGiangVien.assistantSubmission(assistantId, classId), [assistantId, classId]);
  const [reason, setReason] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function review(approve) {
    if (busy) return;
    if (!approve && !reason.trim()) { setError('Nhập lý do để trợ giảng biết cần sửa gì.'); return; }
    setBusy(true); setError('');
    try {
      await apiGiangVien.reviewSubmission(assistantId, classId, { approve, reason: reason.trim(), submissionId: remote.data.id });
      notify(approve ? 'Đã duyệt. Bảng điểm chờ giảng viên xác nhận công bố.' : 'Đã trả bảng điểm cho trợ giảng sửa.');
      navigate('/lecturer/trogiang');
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  return <div className="u-page lc-page">
    <BackLink to="/lecturer/trogiang">{uiT("Trợ giảng của tôi")}</BackLink>
    {!remote.data ? <DangTai error={remote.error} retry={remote.reload} /> : <Card>
      <h3>{uiT(remote.data.test)}</h3>
      <p>{uiT("Duyệt để tiếp nhận điểm vào bảng điểm của lớp. Học viên chỉ thấy điểm sau bước xác nhận công bố.")}</p>
      <BangDuLieu headings={['Học viên', 'Nghe', 'Đọc', 'Nói', 'Viết', 'Ghi chú']}>
        {remote.data.rows.map(row => <tr key={row.studentId}>
          <td translate={row.name ? 'no' : undefined}>{row.name || uiT("Học viên #{0}", undefined, { "0": row.studentId })}</td>
          {row.scores.map((score, i) => <td key={i}>{score}</td>)}<td>{row.note}</td>
        </tr>)}
      </BangDuLieu>
      <label className="lc-field">{uiT("Lý do trả lại (bắt buộc khi trả lại)")}<textarea value={reason} onChange={e => setReason(e.target.value)} maxLength={500} disabled={busy} />
      </label>
      <LoiDuLieu>{uiT(error)}</LoiDuLieu>
      <div className="lc-dialog-footer">
        <Btn variant="ghost" disabled={busy} onClick={() => review(false)}>{uiT("Trả lại để sửa")}</Btn>
        <Btn disabled={busy} onClick={() => review(true)}>{uiT("Duyệt bảng điểm")}</Btn>
      </div>
    </Card>}
  </div>;
}

export default function TroGiang({ requests = false }) {
  const { t: uiT } = useUiLanguage()

  const classes = useLopGiangDay();
  useTieuDeTrang(requests ? uiT("Yêu cầu nhập điểm") : uiT("Trợ giảng của tôi"), uiT("Phân công, cấp quyền có thời hạn và duyệt điểm hỗ trợ"));
  const remote = useDuLieu(() => apiGiangVien.assistants());
  const [modal, setModal] = useState(null);
  const { notify } = useGiangVien();
  function finishUpdate(assistants) {
    remote.setData(assistants); setModal(null); notify('Đã cập nhật quyền trợ giảng');
  }
  if (!remote.data) return <DangTai error={remote.error} retry={remote.reload} />;
  const assistants = remote.data;
  const shown = requests ? assistants.filter(a => a.request || a.pending) : assistants;
  const editableClasses = classes.filter(c => c.canEdit !== false);
  return <div className="u-page lc-page">
    <div className="lc-stats">
      <MiniStat label={uiT("Phân công trợ giảng")} value={assistants.length} />
      <MiniStat label={uiT("Đang được nhập điểm")} value={assistants.filter(a => a.open).length} tone="success" />
      <MiniStat label={uiT("Yêu cầu chờ xử lý")} value={assistants.filter(a => a.request).length} />
      <MiniStat label={uiT("Bảng điểm chờ duyệt")} value={assistants.filter(a => a.pending).length} />
    </div>
    <div className="lc-toolbar">
      <Link to={requests ? '/lecturer/trogiang' : '/lecturer/trogiang/yeucau'}>{requests ? uiT("Tất cả trợ giảng") : uiT("Yêu cầu và bảng điểm chờ duyệt")}</Link>
      <span className="u-grow" /><Btn disabled={!editableClasses.length} onClick={() => setModal('add')}>{uiT("+ Thêm trợ giảng")}</Btn>
    </div>
    <Card>
      {!shown.length ? <p className="lc-empty">{requests ? uiT("Không có yêu cầu hoặc bảng điểm chờ duyệt.") : uiT("Chưa có trợ giảng được phân công.")}</p> :
        <BangDuLieu headings={['Trợ giảng', 'Lớp', 'Quyền hỗ trợ', 'Nhập điểm', 'Thao tác']}>
          {shown.map(a => <tr key={`${a.id}:${a.classId}`}>
            <td><HocVien student={{ id: a.email, name: a.name }} /></td>
            <td>{classes.find(c => c.id === a.classId)?.name || uiT("Lớp #{0}", undefined, { "0": a.classId })}</td>
            <td>{PERMISSIONS.filter(([key]) => a.permissions?.includes(key)).map(([, label]) => label).join(', ') || uiT("Chưa mở")}</td>
            <td><Chip tone={a.open ? 'green' : 'gray'}>{a.open ? uiT("Đang mở") : uiT("Chưa mở / đã đóng")}</Chip>
              {a.request && <p>{uiT("Yêu cầu:")}{' '}{a.requestTitle}<br />{a.requestNote}</p>}
              {a.returned && <p>{uiT("Đã trả lại:")}{' '}{a.returnReason}</p>}
            </td>
            <td>{editableClasses.some(c => c.id === a.classId) && <>
              <Btn variant="ghost" onClick={() => setModal(a)}>{a.request ? uiT("Xử lý yêu cầu") : uiT("Quyền nhập điểm")}</Btn>
              {a.pending && <Link to={`/lecturer/trogiang/duyet/${a.id}?classId=${encodeURIComponent(a.classId)}`}>{uiT("Duyệt")}{' '}{a.submissionTest}</Link>}
            </>}</td>
          </tr>)}
        </BangDuLieu>}
    </Card>
    {modal === 'add' && <ThemTroGiang assistants={assistants} classes={editableClasses} onClose={() => setModal(null)} onDone={finishUpdate} />}
    {modal && modal !== 'add' && <QuyenNhapDiem assistant={modal} onClose={() => setModal(null)} onDone={finishUpdate} />}
  </div>;
}

function nowVietnamLocal() {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Asia/Ho_Chi_Minh',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).formatToParts(new Date()).map((part) => [part.type, part.value]),
  );
  const hour = parts.hour === '24' ? '00' : parts.hour;
  return `${parts.year}-${parts.month}-${parts.day}T${hour}:${parts.minute}`;
}

function formatWindowTime(value, language) {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(String(value || ''));
  if (!match) return value || '—';
  const [, year, month, day, hh, mm] = match;
  const hour24 = Number(hh);
  const hour12 = String(hour24 % 12 || 12).padStart(2, '0');
  const period = language === 'en' ? (hour24 < 12 ? 'AM' : 'PM') : (hour24 < 12 ? 'SA' : 'CH');
  return `${day}/${month}/${year} ${hh}:${mm} (${hour12}:${mm} ${period})`;
}

function defaultGrantRange(bounds) {
  if (!bounds?.opensAt || !bounds?.closesAt) return { start: '', end: '' };
  const now = nowVietnamLocal();
  const start = now > bounds.opensAt && now < bounds.closesAt ? now : bounds.opensAt;
  return { start, end: bounds.closesAt };
}

function QuyenNhapDiem({ assistant, onClose, onDone }) {
  const { language, t: uiT } = useUiLanguage()

  const remote = useDuLieu(() => assistant.request ? Promise.resolve({
    opensAt: assistant.requestWindowStart, closesAt: assistant.requestWindowEnd, test: assistant.requestTitle,
  }) : apiGiangVien.gradingWindow(assistant.classId));
  const [start, setStart] = useState(assistant.requestStart || assistant.start || '');
  const [end, setEnd] = useState(assistant.requestEnd || assistant.end || '');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const bounds = remote.data;

  useEffect(() => {
    if (!bounds?.opensAt || !bounds?.closesAt) return;
    if (start || end) return;
    const defaults = defaultGrantRange(bounds);
    setStart(defaults.start);
    setEnd(defaults.end);
  }, [bounds?.opensAt, bounds?.closesAt]);

  function applyFullWindow() {
    const defaults = defaultGrantRange(bounds);
    setStart(defaults.start);
    setEnd(defaults.end);
    setError('');
  }

  async function save(open) {
    if (busy) return;
    if (open) {
      if (!start || !end || start >= end) {
        setError('Chọn giờ bắt đầu và kết thúc hợp lệ.');
        return;
      }
      if (end <= nowVietnamLocal()) {
        setError('Thời gian kết thúc phải lớn hơn thời điểm hiện tại.');
        return;
      }
      if ((bounds?.opensAt && start < bounds.opensAt) || (bounds?.closesAt && end > bounds.closesAt)) {
        setError('Thời gian cấp quyền phải nằm trong khung giờ kỳ nhập điểm Manager đã thiết lập.');
        return;
      }
    }
    setBusy(true); setError('');
    try {
      onDone(await apiGiangVien.saveAssistant({ ...assistant, open, request: open,
        start: start ? `${start.length === 16 ? start + ':00' : start}+07:00` : '',
        end: end ? `${end.length === 16 ? end + ':00' : end}+07:00` : '',
      }));
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  return <Dialog title={uiT("Quyền nhập điểm · {0}", undefined, { "0": assistant.name })} subtitle={uiT("Chỉ áp dụng cho lớp đang chọn; điểm nhập phải gửi duyệt")} onClose={() => !busy && onClose()}>
    <div className="lc-dialog-body">
      {!bounds ? <DangTai error={remote.error} retry={remote.reload} /> : <>
        <p>{uiT("Kỳ điểm:")}{' '}<strong>{uiT(bounds.test)}</strong></p>
        <p>{uiT("Thời gian được phép:")}{' '}<strong>{formatWindowTime(bounds.opensAt, language)}</strong>{' – '}<strong>{formatWindowTime(bounds.closesAt, language)}</strong></p>
        {bounds.opensAt && bounds.closesAt && (
          <div style={{ marginBottom: 8 }}>
            <Btn type="button" variant="ghost" size="sm" disabled={busy} onClick={applyFullWindow}>
              {uiT("Dùng đúng khung giờ kỳ điểm")}
            </Btn>
          </div>
        )}
        {assistant.request && <p>{uiT("Lý do yêu cầu:")}{' '}{assistant.requestNote}</p>}
        <label className="lc-field">{uiT("Cho phép nhập từ")}<input type="datetime-local" required value={start} min={bounds.opensAt} max={bounds.closesAt} onChange={e => { setStart(e.target.value); setError(''); }} disabled={busy} />
        </label>
        <label className="lc-field">{uiT("Đến")}<input type="datetime-local" required value={end} min={start || bounds.opensAt} max={bounds.closesAt} onChange={e => { setEnd(e.target.value); setError(''); }} disabled={busy} />
        </label>
      </>}
      <LoiDuLieu>{uiT(error)}</LoiDuLieu>
    </div>
    <div className="lc-dialog-footer">
      <Btn variant="ghost" disabled={busy} onClick={onClose}>{uiT("Hủy")}</Btn>
      <Btn variant="ghost" disabled={busy} onClick={() => save(false)}>{assistant.request ? uiT("Từ chối yêu cầu và đóng quyền") : uiT("Đóng quyền nhập điểm")}</Btn>
      <Btn disabled={busy || !bounds?.opensAt || !bounds?.closesAt} onClick={() => save(true)}>{uiT("Cấp quyền nhập điểm")}</Btn>
    </div>
  </Dialog>;
}
function ThemTroGiang({ assistants, classes, onClose, onDone }) {
  const { t: uiT } = useUiLanguage()

  const candidates = useDuLieu(() => apiGiangVien.assistantCandidates());
  const [selectedId, setSelectedId] = useState('');
  const assistantId = selectedId || candidates.data?.[0]?.id || '';
  const [classId, setClassId] = useState(classes[0]?.id || '');
  const [permissions, setPermissions] = useState(['attendance', 'roster']);
  const [error, setError] = useState('');
  const [isSaving, setIsSaving] = useState(false);

  function togglePermission(key, checked) {
    setPermissions(current => {
      if (checked) return [...current, key];
      return current.filter(permission => permission !== key);
    });
  }

  async function addAssistant(event) {
    event.preventDefault();
    setIsSaving(true);
    setError('');
    try {
      if (!classId) throw new Error('Không có lớp phụ trách phù hợp.');
      const alreadyAssigned = assistants.some(assistant => assistant.id === assistantId && assistant.classId === classId);
      if (alreadyAssigned) throw new Error('Trợ giảng đã được phân công vào lớp này.');
      const assistant = candidates.data?.find(item => item.id === assistantId);
      if (!assistant) throw new Error('Chọn một trợ giảng hợp lệ.');
      const updated = await apiGiangVien.saveAssistant({ ...assistant, classId, permissions, open: false, request: false, pending: false });
      onDone(updated);
    } catch (err) {
      setError(err.message);
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <Dialog title={uiT("Thêm trợ giảng")} subtitle={uiT("Phân công trợ giảng hỗ trợ lớp bạn phụ trách")} onClose={onClose}>
      <form onSubmit={addAssistant}>
        <div className="lc-dialog-body">
          {!candidates.data ? (
            <DangTai error={candidates.error} retry={candidates.reload} />
          ) : (
            <label className="lc-field">{uiT("Chọn trợ giảng")}<select className="lc-select" required value={assistantId} onChange={event => setSelectedId(event.target.value)}>
                {candidates.data.map(assistant => <option key={assistant.id} value={assistant.id} translate="no">{assistant.name} · Teaching Assistant</option>)}
              </select>
            </label>
          )}
          <label className="lc-field">{uiT("Lớp phụ trách")}<ChonLop value={classId} onChange={setClassId} classes={classes} /></label>
          <h3>{uiT("Phạm vi hỗ trợ")}</h3>
          {PERMISSIONS.map(([key, label]) => (
            <label key={key} className="lc-check">
              <input type="checkbox" checked={permissions.includes(key)} onChange={event => togglePermission(key, event.target.checked)} />
              {uiT(label)}
            </label>
          ))}
          <p className="u-muted">{uiT("Sau khi phân công, bạn có thể cấp quyền nhập điểm có thời hạn. Điểm trợ giảng gửi phải được bạn duyệt.")}</p>
          <LoiDuLieu>{uiT(error)}</LoiDuLieu>
        </div>
        <div className="lc-dialog-footer">
          <Btn variant="ghost" onClick={onClose}>{uiT("Hủy")}</Btn>
          <Btn type="submit" disabled={isSaving || !assistantId || !classId}>{uiT("Thêm trợ giảng")}</Btn>
        </div>
      </form>
    </Dialog>
  );
}
