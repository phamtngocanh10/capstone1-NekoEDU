import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CheckCircle2, CreditCard, Download, ReceiptText } from 'lucide-react';
import { Btn, Card, DataTable, MiniStat } from '../../../../common/ui/index';
import { useStudentParent } from '../../layout/NguCanhHocVien';
import { getInvoiceAmounts, getInvoiceTitle, getNextOutstandingInvoice, getOutstandingInvoices } from '../../data/xuLyDuLieu';
import { StatusBadge, SectionHeader, EmptyState } from '../shared/DungChung';
import {
  formatDate,
  formatCurrency,
  downloadPdfReport,
  getCourseName,
  getPaymentMethodLabel,
} from '../shared/tienIch';
import DemoPaymentModal from './ThanhToanMau';
import '../../styles/hoc-phi-thong-bao.css';
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


export default function TuitionInvoices() {
  const { t: uiT } = useUiLanguage()

  const { data, student, invoices } = useStudentParent();
  const [searchParams, setSearchParams] = useSearchParams();
  const [error, setError] = useState('');
  const paymentInvoiceId = searchParams.get('thanhToan');
  const selectedInvoice = invoices.find((invoice) => invoice.ma === paymentInvoiceId);
  const unpaidInvoices = getOutstandingInvoices(invoices, student.ma);
  const nextDueInvoice = getNextOutstandingInvoice(invoices, student.ma);
  const nextInvoiceAmounts = nextDueInvoice && getInvoiceAmounts(nextDueInvoice);
  const paidInvoices = invoices.filter((invoice) => invoice.trangThai === 'daThanhToan');
  const paidTotal = invoices.reduce((total, invoice) => total + getInvoiceAmounts(invoice).paid, 0);
  const outstandingTotal = unpaidInvoices.reduce((total, invoice) => total + getInvoiceAmounts(invoice).remaining, 0);

  function selectPaymentInvoice(invoiceId) {
    const nextSearchParams = new URLSearchParams(searchParams);
    if (invoiceId) nextSearchParams.set('thanhToan', invoiceId);
    else nextSearchParams.delete('thanhToan');
    setSearchParams(nextSearchParams, { replace: true });
  }

  function downloadAllInvoices() {
    setError('');
    try {
      downloadPdfReport(
        `Hoa-don-${student.maSo}.pdf`,
        `Lịch sử học phí — ${student.ten}`,
        invoices.flatMap((invoice) => [
          `${getInvoiceTitle(invoice)} | ${invoice.tieuDe} | ${getCourseName(data, invoice.maKhoa)}`,
          `Học phí: ${formatCurrency(getInvoiceAmounts(invoice).total)} | Đã đóng: ${formatCurrency(getInvoiceAmounts(invoice).paid)} | Còn phải đóng: ${formatCurrency(getInvoiceAmounts(invoice).remaining)}`,
          `Ngày thanh toán: ${invoice.ngayThanhToan ? formatDate(invoice.ngayThanhToan) : 'Chưa có'} | ${invoice.phuongThuc ? getPaymentMethodLabel(invoice.phuongThuc) : 'Chưa thanh toán'}`,
          '',
        ])
      );
    } catch (downloadError) {
      setError(downloadError.message);
    }
  }

  const columns = [
    {
      key: 'tieuDe',
      label: 'Kỳ học phí',
      render: (invoice) => (
        <Link className="sp-invoice-title" to={`/student/hocphi/${invoice.ma}`}>
          {uiT(getInvoiceTitle(invoice))}
          <small>{invoice.tieuDe}</small>
          <small>{getCourseName(data, invoice.maKhoa)}</small>
        </Link>
      ),
    },
    {
      key: 'soTien',
      label: 'Học phí',
      render: (invoice) => {
        const amounts = getInvoiceAmounts(invoice);
        return <div>
          <strong>{formatCurrency(amounts.total)}</strong><br />
          <small>{uiT("Đã đóng:")}{' '}{formatCurrency(amounts.paid)}</small><br />
          <small>{uiT("Còn phải đóng:")}{' '}{formatCurrency(amounts.remaining)}</small>
        </div>;
      },
    },
    {
      key: 'ngayThanhToan',
      label: 'Ngày thanh toán',
      render: (invoice) => (invoice.ngayThanhToan ? formatDate(invoice.ngayThanhToan) : '—'),
    },
    {
      key: 'phuongThuc',
      label: 'Phương thức',
      render: (invoice) => (invoice.phuongThuc ? uiT(getPaymentMethodLabel(invoice.phuongThuc)) : '—'),
    },
    {
      key: 'trangThai',
      label: 'Trạng thái',
      render: (invoice) => <StatusBadge status={invoice.trangThai} />,
    },
    {
      key: 'thaoTac',
      label: '',
      render: (invoice) =>
        getInvoiceAmounts(invoice).remaining > 0 && invoice.trangThai !== 'daThanhToan' ? (
          <Btn size="xs" variant="soft" onClick={() => selectPaymentInvoice(invoice.ma)}>{uiT("Thanh toán")}</Btn>
        ) : (
          <Btn size="xs" variant="ghost" to={`/student/hocphi/${invoice.ma}`}>{uiT("Chi tiết")}</Btn>
        ),
    },
  ];

  return (
    <div className="sp-page sp-fees">
      {nextDueInvoice ? (
        <Card className="sp-fees-hero">
          <div>
            <span className="sp-eyebrow">{uiT("Học phí cần thanh toán")}</span>
            <h2>{uiT(getInvoiceTitle(nextDueInvoice))} · {nextDueInvoice.tieuDe}</h2>
            <div className="sp-muted">{uiT("Còn phải đóng")}</div>
            <strong className="sp-fees-amount">{formatCurrency(nextInvoiceAmounts.remaining)}</strong>
            <p>
              {nextInvoiceAmounts.base !== null && nextInvoiceAmounts.discount > 0 && <>{uiT("Học phí gốc:")}{' '}{formatCurrency(nextInvoiceAmounts.base)}{' '}{uiT("· Giảm trừ:")}{' '}{formatCurrency(nextInvoiceAmounts.discount)}<br />
              </>}{uiT("Học phí:")}{' '}{formatCurrency(nextInvoiceAmounts.total)}{' '}{uiT("· Đã đóng:")}{' '}{formatCurrency(nextInvoiceAmounts.paid)}<br />{uiT("Hạn thanh toán:")}{' '}{formatDate(nextDueInvoice.hanThanhToan)} ·{' '}
              {getCourseName(data, nextDueInvoice.maKhoa)}
            </p>
          </div>
          <Btn icon={CreditCard} onClick={() => selectPaymentInvoice(nextDueInvoice.ma)}>{uiT("Thanh toán ngay")}</Btn>
        </Card>
      ) : (
        <Card className="sp-fees-hero sp-fees-hero--paid">
          <CheckCircle2 size={34} />
          <div>
            <h2>
              {invoices.length
                ? uiT("Học phí đã được thanh toán đầy đủ")
                : uiT("Chưa có khoản học phí cần thanh toán")}
            </h2>
            <p>{uiT("Bạn có thể xem các hóa đơn của")}{' '}{student.ten}{' '}{uiT("bên dưới.")}</p>
          </div>
        </Card>
      )}
      <div className="sp-grid-3">
        <MiniStat label={uiT("Tổng học phí đã đóng")} value={formatCurrency(paidTotal)} />
        <MiniStat label={uiT("Số kỳ đã đóng")} value={uiT("{0}/{1} kỳ", undefined, { "0": paidInvoices.length, "1": invoices.length })} />
        <MiniStat label={uiT("Học phí còn phải đóng")} value={formatCurrency(outstandingTotal)} />
      </div>
      {error && (
        <p className="sp-error" role="alert">
          {uiT(error)}
        </p>
      )}
      <Card className="sp-invoice-history">
        <SectionHeader title={uiT("Lịch sử hóa đơn")} description={uiT("Học phí của {0}", undefined, { "0": student.ten })}>
          <Btn
            variant="ghost"
            size="sm"
            icon={Download}
            onClick={downloadAllInvoices}
            disabled={!invoices.length}
          >{uiT("Tải tất cả")}</Btn>
        </SectionHeader>
        {invoices.length ? (
          <DataTable columns={columns} rows={invoices} rowKey="ma" />
        ) : (
          <EmptyState
            title={uiT("Chưa có hóa đơn")}
            description={uiT("Hóa đơn học phí của học viên sẽ được hiển thị tại đây.")}
          />
        )}
      </Card>
      {paymentInvoiceId && (!selectedInvoice || selectedInvoice.trangThai === 'daThanhToan' || getInvoiceAmounts(selectedInvoice).remaining === 0) && (
        <div className="sp-note">
          <ReceiptText size={18} />
          <span>
            {selectedInvoice
              ? uiT("Hóa đơn này đã thanh toán.")
              : uiT("Không tìm thấy hóa đơn thuộc học viên đang chọn.")}
          </span>
          <Btn size="xs" variant="ghost" onClick={() => selectPaymentInvoice(null)}>{uiT("Đóng")}</Btn>
        </div>
      )}
      {selectedInvoice && selectedInvoice.trangThai !== 'daThanhToan' && getInvoiceAmounts(selectedInvoice).remaining > 0 && (
        <DemoPaymentModal
          key={selectedInvoice.ma}
          invoice={selectedInvoice}
          onClose={() => selectPaymentInvoice(null)}
        />
      )}
    </div>
  );
}
