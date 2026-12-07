import { useState } from 'react';
import { BackLink, Btn, Card, Chip, Dialog, MiniStat } from '../../../../common/ui/index';
import { useGiangVien, useTieuDeTrang } from '../../layout/ngucanh';
import { apiGiangVien } from '../../../../api/giangvien';
import { useLopGiangDay } from '../../layout/dulieulophoc';
import { ChonLop, LoiDuLieu, DangTai, HocVien, BangDuLieu, useDuLieu } from '../dungchung/dungchung';

const PERMISSIONS = [
  ['attendance', 'Điểm danh hỗ trợ'],
  ['roster', 'Xem danh sách học viên'],
  ['documents', 'Hỗ trợ học liệu'],
];

export function DuyetDiemTroGiang() {
  useTieuDeTrang('Phân quyền trợ giảng', 'Quy chuẩn phân quyền chấm điểm');
  return (
    <div className="u-page lc-page">
      <BackLink to="/lecturer/trogiang">Trợ giảng của tôi</BackLink>
      <Card>
        <p className="lc-info" style={{ marginTop: 0 }}>
          Theo quy chuẩn phân quyền NEKO EDU, Trợ giảng không có quyền nhập điểm hay tải file điểm. Toàn bộ việc nhập và xác nhận điểm thuộc Giảng viên phụ trách lớp.
        </p>
      </Card>
    </div>
  );
}

export default function TroGiang({ requests = false }) {
  const classes = useLopGiangDay();
  useTieuDeTrang(
    requests ? 'Thông báo phân quyền trợ giảng' : 'Trợ giảng của tôi',
    'Quản lý trợ giảng hỗ trợ điểm danh và theo dõi lớp học',
  );
  const remote = useDuLieu(() => apiGiangVien.assistants());
  const [modal, setModal] = useState(null);
  const [error, setError] = useState('');
  const { notify } = useGiangVien();

  function className(classId) {
    return classes.find(classItem => classItem.id === classId)?.name || `Lớp #${classId}`;
  }

  function finishUpdate(assistants) {
    remote.setData(assistants);
    setModal(null);
    notify('Đã cập nhật phân công trợ giảng');
  }

  if (requests) {
    return (
      <div className="u-page lc-page">
        <BackLink to="/lecturer/trogiang">Trợ giảng của tôi</BackLink>
        <Card>
          <p className="lc-info" style={{ marginTop: 0 }}>
            Trợ giảng không có quyền chấm bài, nhập điểm hoặc tải file điểm theo quy chuẩn phân quyền hệ thống, nên không còn hàng đợi yêu cầu mở quyền nhập điểm.
          </p>
        </Card>
      </div>
    );
  }

  if (!remote.data) return <DangTai error={remote.error} retry={remote.reload} />;
  const assistants = remote.data;
  const attendanceEnabledCount = assistants.filter(a => a.permissions?.includes('attendance')).length;
  const rosterEnabledCount = assistants.filter(a => a.permissions?.includes('roster')).length;
  const editableClasses = classes.filter(c => c.canEdit !== false);

  return (
    <div className="u-page lc-page">
      <LoiDuLieu>{error}</LoiDuLieu>
      <div className="lc-stats">
        <MiniStat label="Trợ giảng đang hỗ trợ" value={assistants.length} />
        <MiniStat label="Lớp có quyền điểm danh" value={attendanceEnabledCount} tone="success" />
        <MiniStat label="Lớp xem danh sách HV" value={rosterEnabledCount} />
        <MiniStat label="Quyền nhập điểm TG" value="Khóa cứng" />
      </div>
      <div className="lc-toolbar">
        <span className="u-grow" />
        <Btn disabled={!editableClasses.length} onClick={() => setModal('add')}>+ Thêm trợ giảng</Btn>
      </div>
      <Card>
        <h3 className="lc-section-title">Trợ giảng trong các lớp của tôi</h3>
        {assistants.length === 0 ? (
          <p className="lc-empty">
            {editableClasses.length
              ? 'Chưa có trợ giảng nào được phân công vào lớp bạn phụ trách.'
              : 'Bạn hiện chưa có lớp phụ trách chính để phân công trợ giảng.'}
          </p>
        ) : (
          <BangDuLieu headings={['Trợ giảng', 'Lớp phụ trách', 'Điểm danh hỗ trợ', 'Xem DS học viên', 'Quyền nhập điểm']}>
            {assistants.map(assistant => (
              <tr key={`${assistant.id}:${assistant.classId}`}>
                <td><HocVien student={{ id: assistant.email, name: assistant.name }} /></td>
                <td>{className(assistant.classId)}</td>
                <td>
                  <Chip tone={assistant.permissions?.includes('attendance') ? 'green' : 'gray'}>
                    {assistant.permissions?.includes('attendance') ? 'Được hỗ trợ' : 'Chưa mở'}
                  </Chip>
                </td>
                <td>
                  <Chip tone={assistant.permissions?.includes('roster') ? 'blue' : 'gray'}>
                    {assistant.permissions?.includes('roster') ? 'Được xem' : 'Chưa mở'}
                  </Chip>
                </td>
                <td>
                  <Chip tone="gray">Không cấp quyền</Chip>
                </td>
              </tr>
            ))}
          </BangDuLieu>
        )}
      </Card>
      <p className="lc-info">
        Theo quy chuẩn phân quyền NEKO EDU, trợ giảng hỗ trợ điểm danh và theo dõi lớp học; toàn bộ thao tác nhập điểm, tải file điểm và công bố điểm do Giảng viên phụ trách thực hiện.
      </p>
      {modal === 'add' && (
        <ThemTroGiang
          assistants={assistants}
          classes={editableClasses}
          onClose={() => setModal(null)}
          onDone={finishUpdate}
        />
      )}
    </div>
  );
}

function ThemTroGiang({ assistants, classes, onClose, onDone }) {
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
    <Dialog title="Thêm trợ giảng" subtitle="Phân công trợ giảng hỗ trợ lớp bạn phụ trách" onClose={onClose}>
      <form onSubmit={addAssistant}>
        <div className="lc-dialog-body">
          {!candidates.data ? (
            <DangTai error={candidates.error} retry={candidates.reload} />
          ) : (
            <label className="lc-field">
              Chọn trợ giảng
              <select className="lc-select" required value={assistantId} onChange={event => setSelectedId(event.target.value)}>
                {candidates.data.map(assistant => <option key={assistant.id} value={assistant.id}>{assistant.name} · Teaching Assistant</option>)}
              </select>
            </label>
          )}
          <label className="lc-field">Lớp phụ trách<ChonLop value={classId} onChange={setClassId} classes={classes} /></label>
          <h3>Phạm vi hỗ trợ</h3>
          {PERMISSIONS.map(([key, label]) => (
            <label key={key} className="lc-check">
              <input type="checkbox" checked={permissions.includes(key)} onChange={event => togglePermission(key, event.target.checked)} />
              {label}
            </label>
          ))}
          <p className="u-muted">Trợ giảng không có quyền chấm điểm hay tải file điểm.</p>
          <LoiDuLieu>{error}</LoiDuLieu>
        </div>
        <div className="lc-dialog-footer">
          <Btn variant="ghost" onClick={onClose}>Hủy</Btn>
          <Btn type="submit" disabled={isSaving || !assistantId || !classId}>Thêm trợ giảng</Btn>
        </div>
      </form>
    </Dialog>
  );
}
