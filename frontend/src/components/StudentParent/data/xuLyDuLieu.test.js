import assert from 'node:assert/strict';
import test from 'node:test';
import {
  getEnrolledCourses, getInvoiceAmounts, getInvoicePeriod, getInvoiceTitle, getInvoices,
  getNextOutstandingInvoice, getNotifications, getOutstandingInvoices, getScoreChange,
} from './xuLyDuLieu.js';

test('switching the selected child scopes classes, invoices, and notification audiences', () => {
  const data = {
    khoaHoc: [{ ma: 'class-a' }, { ma: 'class-b' }, { ma: 'completed' }],
    ghiDanh: [
      { maHocVien: 'a', maKhoa: 'class-a', trangThai: 'dangHoc' },
      { maHocVien: 'b', maKhoa: 'class-b', trangThai: 'dangHoc' },
      { maHocVien: 'a', maKhoa: 'completed', trangThai: 'hoanThanh' },
    ],
    hoaDon: [{ ma: 'invoice-a', maHocVien: 'a' }, { ma: 'invoice-b', maHocVien: 'b' }],
    thongBao: [
      { ma: 'account' },
      { ma: 'invoice-a', maHocVien: 'a' },
      { ma: 'invoice-b', maHocVien: 'b' },
      { ma: 'target-a', maHocVienDuocNhan: ['a'] },
      { ma: 'target-b', maHocVienDuocNhan: ['b'] },
      { ma: 'both', maHocVienDuocNhan: ['a', 'b'] },
      { ma: 'no-target', maHocVienDuocNhan: [] },
    ],
  };
  assert.deepEqual(getEnrolledCourses(data, 'a').map(({ ma }) => ma), ['class-a']);
  assert.deepEqual(getEnrolledCourses(data, 'b').map(({ ma }) => ma), ['class-b']);
  assert.deepEqual(getInvoices(data, 'b').map(({ ma }) => ma), ['invoice-b']);
  assert.deepEqual(getNotifications(data, 'a').map(({ ma }) => ma), ['account', 'invoice-a', 'target-a', 'both']);
  assert.deepEqual(getNotifications(data, 'b').map(({ ma }) => ma), ['account', 'invoice-b', 'target-b', 'both']);
});

test('an empty SQL bootstrap remains empty without invented records', () => {
  const data = { khoaHoc: [], ghiDanh: [], hoaDon: [], thongBao: [] };
  assert.deepEqual(getEnrolledCourses(data, 'missing'), []);
  assert.deepEqual(getInvoices(data, 'missing'), []);
  assert.deepEqual(getNotifications(data, 'missing'), []);
});

test('score change keeps the sign and compares only the same course, scale, and source', () => {
  const prior = { maKhoa: 'class-a', diemTong: 7, thangDiem: 9, nguon: 'assessment' };
  assert.equal(getScoreChange({ ...prior, diemTong: '7.5' }, prior), '+0.5');
  assert.equal(getScoreChange({ ...prior, diemTong: 6.5 }, prior), '-0.5');
  assert.equal(getScoreChange(prior, prior), '0.0');
  assert.equal(getScoreChange({ ...prior, maKhoa: 'class-b' }, prior), undefined);
  assert.equal(getScoreChange({ ...prior, thangDiem: 10 }, prior), undefined);
  assert.equal(getScoreChange({ ...prior, nguon: 'legacy' }, prior), undefined);
  assert.equal(getScoreChange(prior, undefined), undefined);
});

const monthlyInvoices = () => [
  { ma: 'september', maHocVien: 'a', tieuDe: 'HD-202609-HS001', kyHocPhi: '2026-09',
    hanThanhToan: '2026-09-07', soTienGoc: 1000000, soTienGiamTru: 0, soTien: 1000000, soTienDaThanhToan: 0,
    conLai: 1000000, trangThai: 'chuaThanhToan' },
  { ma: 'august', maHocVien: 'a', tieuDe: 'HD-202608-HS001', kyHocPhi: '2026-08',
    hanThanhToan: '2026-08-07', soTienGoc: 1000000, soTienGiamTru: 125000, soTien: 875000, soTienDaThanhToan: 0,
    conLai: 875000, trangThai: 'chuaThanhToan' },
  { ma: 'july', maHocVien: 'a', tieuDe: 'HD-202607-HS001', kyHocPhi: '2026-07',
    hanThanhToan: '2026-07-07', soTienGoc: 1000000, soTienGiamTru: 125000, soTien: 875000, soTienDaThanhToan: 0,
    conLai: 875000, trangThai: 'chuaThanhToan' },
];

test('the oldest outstanding invoice is stable across descending API months and preserves actual monthly charges', () => {
  const invoices = monthlyInvoices();
  const originalOrder = invoices.map(({ ma }) => ma);
  const oldest = getNextOutstandingInvoice(invoices, 'a');
  assert.equal(oldest.tieuDe, 'HD-202607-HS001');
  assert.equal(getInvoiceTitle(oldest), 'Học phí 07/2026');
  assert.deepEqual(getOutstandingInvoices(invoices, 'a').map(({ ma }) => ma), ['july', 'august', 'september']);
  assert.deepEqual(invoices.map(({ ma }) => ma), originalOrder);
  assert.deepEqual(invoices.map((invoice) => getInvoiceAmounts(invoice).total), [1000000, 875000, 875000]);
  assert.equal(getOutstandingInvoices(invoices, 'a').reduce((sum, invoice) => sum + getInvoiceAmounts(invoice).remaining, 0), 2750000);
  assert.deepEqual(getInvoiceAmounts(oldest), { total: 875000, paid: 0, remaining: 875000, base: 1000000, discount: 125000 });
});

test('partial receipts keep final charge, paid amount, and remaining balance distinct', () => {
  const invoices = monthlyInvoices();
  Object.assign(invoices[2], { soTienDaThanhToan: '300000', conLai: '575000' });
  const next = getNextOutstandingInvoice(invoices, 'a');
  assert.equal(next.ma, 'july');
  assert.deepEqual(getInvoiceAmounts(next), { total: 875000, paid: 300000, remaining: 575000, base: 1000000, discount: 125000 });
  assert.equal(getInvoiceAmounts({ soTien: '875000', soTienDaThanhToan: '300000' }).remaining, 575000);
  assert.equal(getOutstandingInvoices(invoices, 'a').reduce((sum, invoice) => sum + getInvoiceAmounts(invoice).remaining, 0), 2450000);
  Object.assign(invoices[2], { soTienDaThanhToan: 875000, conLai: 0, trangThai: 'daThanhToan' });
  assert.equal(getNextOutstandingInvoice(invoices, 'a').ma, 'august');
  assert.equal(getInvoiceAmounts(invoices[2]).remaining, 0);
});

test('invoice selection never falls back to another child or a settled balance', () => {
  const invoices = [
    ...monthlyInvoices(),
    { ...monthlyInvoices()[2], ma: 'other-child', maHocVien: 'b', hanThanhToan: '2026-06-07' },
    { ...monthlyInvoices()[2], ma: 'zero-balance', conLai: 0, hanThanhToan: '2026-05-07' },
  ];
  assert.equal(getNextOutstandingInvoice(invoices, 'a').ma, 'july');
  assert.equal(getNextOutstandingInvoice(invoices, 'b').ma, 'other-child');
  assert.equal(getNextOutstandingInvoice(invoices, 'missing'), undefined);
  assert.equal(getNextOutstandingInvoice(invoices, undefined), undefined);
  assert.equal(getNextOutstandingInvoice([], 'a'), undefined);
});

test('period and discount presentation uses provided invoice fields without inventing discount reasons', () => {
  assert.equal(getInvoicePeriod({ kyHocPhi: '2026-07' }), '07/2026');
  assert.equal(getInvoicePeriod({ kyHocPhi: '2026-07-01' }), '07/2026');
  assert.equal(getInvoicePeriod({ kyHocPhi: '2026-13' }), 'Chưa xác định');
  assert.equal(getInvoicePeriod({}), 'Chưa xác định');
  assert.equal(getInvoiceAmounts({ soTien: 875000 }).base, null);
  assert.equal(getInvoiceAmounts({ soTien: 875000 }).discount, null);
  assert.equal(getInvoiceAmounts({ soTien: 875000, soTienGoc: 1000000 }).discount, null);
  assert.equal(getInvoiceAmounts({ soTien: 875000, soTienGoc: 1000000, soTienGiamTru: 125000 }).discount, 125000);
  assert.equal(getInvoiceAmounts(monthlyInvoices()[0]).discount, 0);
});
