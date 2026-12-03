// Display selectors only. Mutations are validated and persisted by the API.
export function getSelectedStudent(data) {
  return data.hocVien.find((student) => student.ma === data.maHocVien) ?? data.hocVien[0];
}

export function getEnrolledCourses(data, studentId) {
  const ids = new Set(data.ghiDanh.filter((item) => item.maHocVien === studentId && item.trangThai === 'dangHoc').map((item) => item.maKhoa));
  return data.khoaHoc.filter((course) => ids.has(course.ma));
}

export function getInvoices(data, studentId) {
  return data.hoaDon.filter((invoice) => invoice.maHocVien === studentId);
}

function invoiceNumber(value) {
  if (value === null || value === undefined || value === '') return null;
  const amount = Number(value);
  return Number.isFinite(amount) ? amount : null;
}

export function getInvoiceAmounts(invoice) {
  const total = invoiceNumber(invoice.soTien) ?? 0;
  const paid = invoiceNumber(invoice.soTienDaThanhToan) ?? 0;
  const base = invoiceNumber(invoice.soTienGoc);
  return {
    total,
    paid,
    remaining: Math.max(0, invoiceNumber(invoice.conLai) ?? total - paid),
    base,
    discount: invoiceNumber(invoice.soTienGiamTru),
  };
}

export function getInvoicePeriod(invoice) {
  const period = /^(\d{4})-(0[1-9]|1[0-2])(?:-\d{2})?$/.exec(invoice.kyHocPhi ?? '');
  return period ? `${period[2]}/${period[1]}` : 'Chưa xác định';
}

export function getInvoiceTitle(invoice) {
  return `Học phí ${getInvoicePeriod(invoice)}`;
}

export function getOutstandingInvoices(invoices, studentId) {
  if (studentId === null || studentId === undefined) return [];
  return invoices
    .filter((invoice) => invoice.maHocVien === studentId
      && invoice.trangThai !== 'daThanhToan' && getInvoiceAmounts(invoice).remaining > 0)
    .sort((previous, next) => String(previous.hanThanhToan || '9999').localeCompare(String(next.hanThanhToan || '9999'))
      || String(previous.kyHocPhi || '9999').localeCompare(String(next.kyHocPhi || '9999'))
      || String(previous.ma).localeCompare(String(next.ma)));
}

export function getNextOutstandingInvoice(invoices, studentId) {
  return getOutstandingInvoices(invoices, studentId)[0];
}

export function getNotifications(data, studentId) {
  return data.thongBao.filter((item) => (!item.maHocVien || item.maHocVien === studentId)
    && (!item.maHocVienDuocNhan || item.maHocVienDuocNhan.includes(studentId)));
}

export function getScoreChange(current, previous) {
  if (!current || !previous || current.maKhoa !== previous.maKhoa
    || Number(current.thangDiem) !== Number(previous.thangDiem)
    || current.nguon !== previous.nguon) return undefined;
  const difference = Number(current.diemTong) - Number(previous.diemTong);
  if (!Number.isFinite(difference)) return undefined;
  return `${difference > 0 ? '+' : ''}${difference.toFixed(1)}`;
}
