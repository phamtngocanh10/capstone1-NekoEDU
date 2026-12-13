import { useEffect, useRef, useState } from 'react';
import { Download, RefreshCw } from 'lucide-react';
import { Btn, Card, Chip, DataTable } from '../../common/ui';
import { usePageHeader } from '../Manager/layout/ManagerContext';
import { getPersonalPayroll } from '../../api/staffPayroll';
import './personalPayroll.css';
import { useLanguage as useUiLanguage } from "../../i18n/LanguageContext";


const money = value => value == null ? 'Chưa cấu hình' : `${Number(value).toLocaleString('vi-VN')}đ`;
const hours = minutes => `${(Number(minutes || 0) / 60).toLocaleString('vi-VN', { maximumFractionDigits: 2 })} giờ`;
const dateLabel = value => value ? value.split('-').reverse().join('/') : '—';
const STATUS = { DRAFT: 'Chưa chốt lương', APPROVED: 'Đã chốt · chưa thanh toán', PAID: 'Đã thanh toán' };
const WORK_STATUS = { PRESENT: 'Có mặt', LATE: 'Đi trễ', ABSENT: 'Vắng', SUBSTITUTE: 'Dạy thay', CANCELLED: 'Buổi hủy' };
const currentMonth = () => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Ho_Chi_Minh', year: 'numeric', month: '2-digit' }).format(new Date());
const csvCell = value => {
  const raw = String(value ?? '');
  const safe = typeof value === 'number' || !/^[\s]*[=+@-]/.test(raw) ? raw : `'${raw}`;
  return `"${safe.replaceAll('"', '""')}"`;
};
const savedHours = payroll => payroll.approvedMinutes != null ? hours(payroll.approvedMinutes)
  : Number(payroll.monthHours) > 0 ? `${Number(payroll.monthHours).toLocaleString('vi-VN')} giờ` : '—';
const isBaseSalary = payroll => payroll.basis !== 'SESSION' && payroll.payModel === 'BASE_PLUS_EXTRA';
const exactMinutes = minutes => minutes == null ? '—' : `${Number(minutes).toLocaleString('vi-VN')} phút · ${hours(minutes)}`;
const payModelLabel = payroll => payroll.basis === 'SESSION' ? 'Theo buổi'
  : isBaseSalary(payroll) ? 'Lương cơ bản tháng + tiền dạy lớp ngoài định mức' : 'Theo giờ';
const policyStartLabel = payroll => payroll.defaultFromStart ? 'Áp dụng từ đầu thời gian làm việc'
  : payroll.effectiveFrom ? `Áp dụng từ ${dateLabel(payroll.effectiveFrom)}` : 'Chưa xác nhận ngày bắt đầu áp dụng';
const selectedClassNames = data => (data.payroll.extraClassIds || []).map(id =>
  (data.assignedClasses || []).find(row => Number(row.id) === Number(id))?.name
    || data.sessions.find(row => Number(row.classId) === Number(id))?.className
    || `Lớp #${id}`);

function exportTimesheet(data) {
  const payroll = data.payroll;
  const baseSalary = isBaseSalary(payroll);
  const extraClassIds = new Set((payroll.extraClassIds || []).map(Number));
  const rows = [
    ['Họ và tên', data.staff.name], ['Tháng', data.month],
    ['Trạng thái lương', STATUS[payroll.status] || payroll.status],
    ['Cách tính', payModelLabel(payroll)],
    ['Giờ đã duyệt / đã lưu', savedHours(payroll)],
    ['Tổng phút được duyệt / đã lưu', payroll.approvedMinutes ?? 'Không có trong dữ liệu đã lưu'],
    ['Số buổi đã lưu', payroll.sessionCount],
    ...(baseSalary ? [
      ['Lương cơ bản / tháng', payroll.baseSalary ?? 'Chưa cấu hình'],
      ['Số lớp trong lương cơ bản', payroll.includedClassCount],
      ['Phút thuộc lương cơ bản', payroll.baseMinutes ?? 'Chưa có dữ liệu'],
      ['Phút dạy lớp ngoài định mức được duyệt', payroll.extraMinutes ?? 'Chưa có dữ liệu'],
      ['Đơn giá lớp ngoài định mức / giờ', payroll.extraRate ?? 'Chưa cấu hình'],
      ['Xác nhận đơn giá lớp ngoài định mức', payroll.extraRateConfirmed ? 'Đã xác nhận' : 'Chưa xác nhận'],
      ['Lớp tính thêm trong tháng', selectedClassNames(data).join('; ')
        || ((payroll.policyIssues || []).length ? 'Chờ quản lý chọn hoặc đối soát' : 'Không có lớp ngoài định mức')],
      ['Thời gian áp dụng', policyStartLabel(payroll)],
      ['Tình trạng quy định lương', payroll.policyConfirmed ? 'Đã xác nhận' : 'Cần quản lý đối soát'],
      ['Vấn đề cần đối soát', (payroll.policyIssues || []).join('; ')],
      ['Nguyên tắc lương cơ bản', 'Không tự giảm lương cơ bản theo số buổi vắng'],
    ] : [
      ['Đơn giá / giờ', payroll.basis === 'SESSION' ? 'Theo bảng lương đã lưu' : payroll.rate ?? 'Chưa cấu hình'],
    ]),
    ['Phụ cấp / thưởng', payroll.bonus], ['Khấu trừ', payroll.deduction],
    [payroll.status === 'DRAFT' ? 'Tổng lương dự tính' : 'Tổng lương', payroll.pay ?? 'Chưa tính'], [],
    ['Ngày', 'Lớp', ...(baseSalary ? ['Nhóm tính lương'] : []), 'Giờ theo lịch', 'Phút theo lịch', 'Giờ thực tế', 'Phút được duyệt', 'Kết quả', 'Xác nhận', 'Ghi chú'],
    ...data.sessions.map(session => [session.date, session.className,
      ...(baseSalary ? [extraClassIds.has(Number(session.classId)) ? 'Lớp ngoài định mức' : 'Thuộc lương cơ bản'] : []),
      `${session.plannedStart}–${session.plannedEnd}`, session.plannedMinutes,
      session.actualStart && session.actualEnd ? `${session.actualStart}–${session.actualEnd}` : '',
      session.actualMinutes ?? '', WORK_STATUS[session.workStatus] || '',
      session.approvedAt ? 'Đã duyệt' : 'Chưa xác nhận', session.reason]),
  ];
  const blob = new Blob(['\uFEFF', rows.map(row => row.map(csvCell).join(',')).join('\r\n')], { type: 'text/csv;charset=utf-8;' });
  const source = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = source;
  link.download = `bang-cong-${data.staff.staffCode || data.staff.id}-${data.month}.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(source), 1000);
}

export default function PersonalPayroll() {
  const { t: uiT } = useUiLanguage()

  usePageHeader(uiT("Bảng công & lương"), uiT("Giờ làm được quản lý xác nhận theo từng buổi"));
  const [month, setMonth] = useState(currentMonth);
  const [version, setVersion] = useState(0);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const request = useRef(0);

  useEffect(() => {
    const id = ++request.current;
    setData(null);
    setLoading(true);
    setError('');
    getPersonalPayroll(month).then(result => {
      if (request.current === id) setData(result);
    }).catch(failure => {
      if (request.current === id) setError(failure.response?.data?.message || failure.message);
    }).finally(() => { if (request.current === id) setLoading(false); });
    return () => { request.current++; };
  }, [month, version]);

  const baseSalary = data ? isBaseSalary(data.payroll) : false;
  const extraClassIds = new Set((data?.payroll.extraClassIds || []).map(Number));
  const policyIssues = data?.payroll.policyIssues || [];
  const columns = [
    { key: 'date', label: 'Ngày / lớp', render: row => <><strong>{dateLabel(row.date)}</strong><div>{row.className}</div></> },
    ...(baseSalary ? [{ key: 'payGroup', label: 'Nhóm tính lương', render: row =>
      extraClassIds.has(Number(row.classId)) ? <Chip tone="amber">{uiT("Lớp ngoài định mức")}</Chip> : uiT("Thuộc lương cơ bản") }] : []),
    { key: 'plannedStart', label: 'Theo lịch', render: row => <>{row.plannedStart}–{row.plannedEnd}<div className="staff-payroll-muted">{uiT(hours(row.plannedMinutes))}</div></> },
    { key: 'actualStart', label: 'Thực tế', render: row => row.actualStart && row.actualEnd ? `${row.actualStart}–${row.actualEnd}` : '—' },
    { key: 'actualMinutes', label: 'Giờ được duyệt', render: row => row.approvedAt ? uiT(hours(row.actualMinutes)) : '—' },
    { key: 'workStatus', label: 'Kết quả', render: row => WORK_STATUS[row.workStatus] ? uiT(WORK_STATUS[row.workStatus]) : (row.sessionStatus === 'CANCELLED' ? uiT('Buổi hủy') : '—') },
    { key: 'approvedAt', label: 'Xác nhận', render: row => <Chip tone={row.approvedAt ? 'green' : 'amber'}>{row.approvedAt ? uiT("Đã duyệt") : row.needsConfirmation ? uiT("Chờ xác nhận") : row.sessionStatus === 'CANCELLED' ? uiT("Buổi hủy") : uiT("Chưa diễn ra")}</Chip> },
    { key: 'reason', label: 'Ghi chú', render: row => <>{row.reason || '—'}{row.approverName && <div className="staff-payroll-muted">{row.approverName}</div>}</> },
  ];

  return <div className="u-page staff-payroll">
    <div className="staff-payroll-toolbar">
      <label>{uiT("Tháng")}{' '}<input type="month" value={month} onChange={event => { if (event.target.value) setMonth(event.target.value); }} /></label>
      <div>
        <Btn variant="soft" icon={RefreshCw} disabled={loading} onClick={() => setVersion(value => value + 1)}>{uiT("Tải lại")}</Btn>
        <Btn variant="soft" icon={Download} disabled={loading || !data} onClick={() => exportTimesheet(data)}>{uiT("Xuất bảng công")}</Btn>
      </div>
    </div>
    {loading && <Card role="status">{uiT("Đang tải bảng công…")}</Card>}
    {error && <Card role="alert">{uiT(error)}</Card>}
    {data && <>
      <div className="staff-payroll-summary">
        <Card><span>{uiT("Giờ theo lịch")}</span><strong>{Number(data.payroll.plannedHours || 0).toLocaleString('vi-VN')}{' '}{uiT("giờ")}</strong></Card>
        <Card><span>{data.payroll.approvedMinutes == null ? uiT("Giờ đã lưu") : uiT("Giờ đã duyệt")}</span><strong>{uiT(savedHours(data.payroll))}</strong></Card>
        <Card><span>{uiT("Buổi chờ xác nhận")}</span><strong>{data.payroll.pendingCount || 0}</strong></Card>
        <Card><span>{data.payroll.status === 'DRAFT' ? uiT("Lương dự tính") : uiT("Lương tháng")}</span><strong>{uiT(money(data.payroll.pay))}</strong><Chip tone={data.payroll.status === 'PAID' ? 'green' : 'amber'}>{uiT(STATUS[data.payroll.status] || "Chưa chốt lương")}</Chip></Card>
      </div>
      <Card>
        <div className="staff-payroll-amounts">
          {data.payroll.basis === 'SESSION'
            ? <span>{uiT("Cách tính:")}{' '}<strong>{uiT("Theo buổi ·")}{' '}{data.payroll.sessionCount || 0}{' '}{uiT("buổi đã lưu")}</strong></span>
            : baseSalary ? <>
              <span>{uiT("Lương cơ bản:")}{' '}<strong>{uiT(money(data.payroll.baseSalary))}{' '}{uiT("/ tháng")}</strong></span>
              <span>{uiT("Định mức trong lương cơ bản:")}{' '}<strong>{data.payroll.includedClassCount}{' '}{uiT("lớp")}</strong></span>
              <span>{uiT("Đơn giá lớp ngoài định mức:")}{' '}<strong>{uiT(money(data.payroll.extraRate))}{data.payroll.extraRate != null && uiT("/ giờ")}</strong></span>
            </> : <span>{uiT("Đơn giá:")}{' '}<strong>{uiT(money(data.payroll.rate))}{data.payroll.rate != null && uiT("/ giờ")}</strong></span>}
          <span>{uiT("Phụ cấp / thưởng:")}{' '}<strong>{uiT(money(data.payroll.bonus))}</strong></span>
          <span>{uiT("Khấu trừ:")}{' '}<strong>{uiT(money(data.payroll.deduction))}</strong></span>
        </div>
        {baseSalary && <>
          <p><strong>{uiT("Cách tính:")}</strong>{' '}{uiT("Lương cơ bản tháng + tiền dạy lớp ngoài định mức + phụ cấp / thưởng − khấu trừ.")}</p>
          <p><strong>{uiT("Thời gian thuộc lương cơ bản:")}</strong> {uiT(exactMinutes(data.payroll.baseMinutes))}.<br />
            <strong>{uiT("Thời gian dạy lớp ngoài định mức được duyệt:")}</strong> {uiT(exactMinutes(data.payroll.extraMinutes))}.</p>
          <p><strong>{uiT("Lớp tính thêm trong tháng:")}</strong> {selectedClassNames(data).join(', ')
            || (policyIssues.length ? uiT('Chờ quản lý chọn hoặc đối soát.') : uiT('Không có lớp ngoài định mức.'))}</p>
          <p>{uiT(policyStartLabel(data.payroll))}</p>
          <p><Chip tone={data.payroll.policyConfirmed ? 'green' : 'amber'}>{data.payroll.policyConfirmed
            ? uiT("Đã xác nhận quy định lương") : uiT("Quy định lương cần quản lý đối soát")}</Chip>{' '}
            <Chip tone={data.payroll.extraRateConfirmed ? 'green' : 'amber'}>{data.payroll.extraRateConfirmed
              ? uiT("Đã xác nhận đơn giá lớp ngoài định mức") : uiT("Chưa xác nhận đơn giá lớp ngoài định mức")}</Chip></p>
          {policyIssues.length > 0 && <div role="status"><p><strong>{uiT("Cần quản lý đối soát trước khi chốt lương:")}</strong></p>
            <ul>{policyIssues.map((issue, index) => <li key={`${index}-${issue}`}>{uiT(issue)}</li>)}</ul>
          </div>}
        </>}
        {data.payroll.adjustmentReason && <p>{data.payroll.adjustmentReason}</p>}
        {data.payroll.paidAt && <p>{uiT("Thanh toán:")}{' '}{new Date(data.payroll.paidAt).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })}{data.payroll.paymentReference ? ` · ${data.payroll.paymentReference}` : ''}</p>}
        {data.payroll.legacy && <p>{uiT("Bảng lương đã lưu theo buổi. Các số tiền đã chốt được giữ nguyên.")}</p>}
      </Card>
      <Card pad={false}><DataTable columns={columns} rows={data.sessions} empty={uiT("Tháng này chưa có buổi được phân công.")} /></Card>
    </>}
  </div>;
}
