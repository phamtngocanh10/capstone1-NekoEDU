import { useState } from 'react';
import { useParams } from 'react-router-dom';
import { CreditCard, Download, ReceiptText } from 'lucide-react';
import { BackLink, Btn, Card } from '../../../../common/ui/index';
import { useStudentParent } from '../../layout/NguCanhHocVien';
import { getInvoiceAmounts, getInvoicePeriod, getInvoiceTitle } from '../../data/xuLyDuLieu';
import { StatusBadge, EmptyState } from '../shared/DungChung';
import {
  formatDate,
  formatCurrency,
  downloadPdfReport,
  getCourseName,
  getPaymentMethodLabel,
} from '../shared/tienIch';
import '../../styles/hoc-phi-thong-bao.css';
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


function getInvoiceDetails(data, student, invoice) {
  const amounts = getInvoiceAmounts(invoice);

  return [
    ['Học viên', `${student.ten} · ${student.maSo}`],
    ['Lớp học', getCourseName(data, invoice.maKhoa)],
    ['Mã hóa đơn', invoice.tieuDe],
    ['Kỳ học phí', getInvoicePeriod(invoice)],
    ...(amounts.base !== null && amounts.discount > 0 ? [
      ['Học phí gốc', formatCurrency(amounts.base)],
      ['Giảm trừ học phí', formatCurrency(amounts.discount)],
    ] : []),
    ['Học phí phải đóng', formatCurrency(amounts.total)],
    ['Đã đóng', `${formatCurrency(amounts.paid)}${Number(invoice.soDotDaDong || 0) > 0 ? ` (${invoice.soDotDaDong} đợt)` : ''}`],
    ['Số dư còn phải đóng', formatCurrency(amounts.remaining)],
    ['Hạn thanh toán', formatDate(invoice.hanThanhToan)],
    [
      'Ngày thanh toán',
      invoice.ngayThanhToan ? formatDate(invoice.ngayThanhToan) : 'Chưa thanh toán',
    ],
    ['Phương thức', invoice.phuongThuc ? getPaymentMethodLabel(invoice.phuongThuc) : '—'],
    ['Mã giao dịch', invoice.maGiaoDich || '—'],
  ];
}

export default function InvoiceDetails() {
  const { t: uiT } = useUiLanguage()

  const { maHoaDon: invoiceId } = useParams();
  const { data, student, invoices } = useStudentParent();
  const [error, setError] = useState('');
  const invoice = invoices.find((invoiceItem) => invoiceItem.ma === invoiceId);

  if (!invoice) {
    return (
      <EmptyState
        title={uiT("Không tìm thấy hóa đơn")}
        description={uiT("Hóa đơn không tồn tại hoặc không thuộc học viên đang chọn.")}
      >
        <Btn to="/student/hocphi" variant="soft">{uiT("Về Học phí & Hóa đơn")}</Btn>
      </EmptyState>
    );
  }

  const invoiceDetails = getInvoiceDetails(data, student, invoice);
  const isPaid = invoice.trangThai === 'daThanhToan';

  function downloadInvoice() {
    setError('');
    try {
      downloadPdfReport(`Hoa-don-${invoice.tieuDe}.pdf`, getInvoiceTitle(invoice), [
        'NEKO EDU — THÔNG TIN HỌC PHÍ',
        ...invoiceDetails.map(([label, value]) => `${label}: ${value}`),
        `Trạng thái: ${isPaid ? 'Đã thanh toán' : 'Chưa thanh toán'}`,
        'Bản tổng hợp học phí từ hồ sơ trung tâm. Liên hệ trung tâm để nhận chứng từ thu tiền.',
      ]);
    } catch (downloadError) {
      setError(downloadError.message);
    }
  }

  return (
    <div className="sp-page sp-invoice-detail">
      <BackLink to="/student/hocphi">{uiT("Học phí & Hóa đơn")}</BackLink>
      <Card className="sp-invoice-paper">
        <div className="sp-invoice-heading">
          <div>
            <span className="sp-eyebrow">
              <ReceiptText size={16} /> NEKO EDU
            </span>
            <h2>{uiT(getInvoiceTitle(invoice))}</h2>
          </div>
          <StatusBadge status={invoice.trangThai} />
        </div>
        <dl className="sp-invoice-lines">
          {invoiceDetails.map(([label, value]) => (
            <div key={label} className={label === 'Học phí phải đóng' ? 'sp-invoice-total' : ''}>
              <dt>{uiT(label)}</dt>
              <dd>{['Học viên', 'Lớp học', 'Mã hóa đơn', 'Mã giao dịch'].includes(label) ? value : uiT(value)}</dd>
            </div>
          ))}
        </dl>
        <p className="sp-muted">{uiT("Khoản đã thu được cập nhật sau khi trung tâm xác nhận thanh toán. Cổng trực tuyến áp dụng thanh toán 1 lần toàn bộ số dư còn lại; trường hợp cần chia nhiều đợt, vui lòng liên hệ quầy giáo vụ trung tâm.")}</p>
        {error && (
          <p className="sp-error" role="alert">
            {uiT(error)}
          </p>
        )}
        <div className="sp-toolbar">
          <Btn icon={Download} variant="soft" onClick={downloadInvoice}>{uiT("Tải hóa đơn (PDF)")}</Btn>
          {invoice.trangThai !== 'daThanhToan' && getInvoiceAmounts(invoice).remaining > 0 && (
            <Btn
              icon={CreditCard}
              to={`/student/hocphi?thanhToan=${encodeURIComponent(invoice.ma)}`}
            >{uiT("Thanh toán ngay")}</Btn>
          )}
        </div>
      </Card>
    </div>
  );
}
