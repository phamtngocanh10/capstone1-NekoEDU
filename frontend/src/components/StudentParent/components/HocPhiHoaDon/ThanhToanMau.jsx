import { useEffect, useId, useRef, useState } from 'react';
import { CheckCircle2, Copy, ImagePlus, X } from 'lucide-react';
import { Btn, Chip, SelectField, TextField } from '../../../../common/ui/index';
import { paymentAccountQrSource } from '../../../../api/studentPortal';
import { useStudentParent } from '../../layout/NguCanhHocVien';
import { getInvoiceAmounts, getInvoiceTitle } from '../../data/xuLyDuLieu';
import { Dialog } from '../shared/DungChung';
import { formatDate, formatCurrency, getCourseName } from '../shared/tienIch';
import { paymentRequestProof, preparePaymentProof, PROOF_ACCEPT, transferNote } from './paymentProof';
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


export function PaymentAccount({ account, note, notify }) {
  const { t: uiT } = useUiLanguage()

  const [qrUrl, setQrUrl] = useState('');
  const [qrError, setQrError] = useState('');
  useEffect(() => {
    if (!account?.qrImagePath) return;
    let active = true;
    let objectUrl;
    setQrUrl('');
    setQrError('');
    paymentAccountQrSource(account.qrImagePath).then((url) => {
      objectUrl = url;
      if (active) setQrUrl(url);
      else URL.revokeObjectURL(url);
    }).catch(() => { if (active) setQrError('Không tải được mã QR. Bạn có thể chuyển khoản bằng số tài khoản bên dưới.'); });
    return () => { active = false; if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [account?.qrImagePath]);
  async function copy(value) {
    try { await navigator.clipboard.writeText(value); notify('Đã sao chép.'); }
    catch { notify('Không sao chép được. Bạn có thể chọn và sao chép thông tin trên màn hình.'); }
  }
  if (!account?.accountNumber || !account?.accountHolder || !account?.bankName) {
    return <p className="sp-note" role="status">{uiT("Chưa có thông tin tài khoản nhận học phí. Vui lòng liên hệ trung tâm trước khi chuyển khoản.")}</p>;
  }
  return <section className="sp-payment-account" aria-label={uiT("Tài khoản nhận học phí")}>
    <div className="sp-payment-account-details">
      <h3>{uiT("Tài khoản nhận học phí")}</h3>
      <dl>
        <div><dt>{uiT("Ngân hàng")}</dt><dd>{account.bankName}</dd></div>
        <div><dt>{uiT("Chủ tài khoản")}</dt><dd>{account.accountHolder}</dd></div>
        <div><dt>{uiT("Số tài khoản")}</dt><dd className="sp-payment-copy"><strong>{account.accountNumber}</strong><Btn size="xs" variant="ghost" icon={Copy} aria-label={uiT("Sao chép số tài khoản")} onClick={() => copy(account.accountNumber)}>{uiT("Sao chép")}</Btn></dd></div>
        {note && <div><dt>{uiT("Nội dung chuyển khoản")}</dt><dd className="sp-payment-copy"><span>{note}</span><Btn size="xs" variant="ghost" icon={Copy} aria-label={uiT("Sao chép nội dung chuyển khoản")} onClick={() => copy(note)}>{uiT("Sao chép")}</Btn></dd></div>}
      </dl>
    </div>
    {account.qrImagePath && <div className="sp-payment-account-qr">
      {qrUrl ? <><img src={qrUrl} alt={uiT("Mã QR chuyển khoản đến {0}, {1}", undefined, { "0": account.accountHolder, "1": account.bankName })} /><div className="sp-payment-qr-actions"><a href={qrUrl} target="_blank" rel="noreferrer">{uiT("Xem mã QR")}</a><a href={qrUrl} download="Ma-QR-hoc-phi.jpg">{uiT("Tải mã QR")}</a></div></>
        : !qrError && <p role="status">{uiT("Đang tải mã QR…")}</p>}
      {qrError && <p role="status">{uiT(qrError)}</p>}
    </div>}
  </section>;
}

export default function PaymentRequestModal({ invoice, onClose }) {
  const { t: uiT } = useUiLanguage()

  const { data, student, payInvoice, notify } = useStudentParent();
  const [paymentMethod, setPaymentMethod] = useState('chuyenKhoan');
  const [reference, setReference] = useState('');
  const [proof, setProof] = useState(null);
  const [previewUrl, setPreviewUrl] = useState('');
  const [requestKey] = useState(() => crypto.randomUUID());
  const [submitting, setSubmitting] = useState(false);
  const [reading, setReading] = useState(false);
  const [error, setError] = useState('');
  const busy = useRef(false);
  const mounted = useRef(true);
  const fileInput = useRef(null);
  const fileId = useId();
  const pending = Boolean(invoice.yeuCauThanhToan);
  const amounts = getInvoiceAmounts(invoice);
  const paidInstallments = Number(invoice.soDotDaDong ?? (amounts.paid > 0 ? 1 : 0));
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  useEffect(() => () => { if (previewUrl) URL.revokeObjectURL(previewUrl); }, [previewUrl]);
  const close = () => { if (!submitting && !reading) onClose(); };
  async function selectProof(event) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file || submitting || reading) return;
    setError('');
    setReading(true);
    try {
      const prepared = await preparePaymentProof(file);
      if (!mounted.current) return;
      setProof(prepared);
      setPreviewUrl(URL.createObjectURL(file));
    } catch (failure) { if (mounted.current) setError(failure.message); }
    finally { if (mounted.current) setReading(false); }
  }
  function removeProof() {
    setProof(null);
    setPreviewUrl('');
    setError('');
  }
  async function confirmPayment(event) {
    event.preventDefault();
    if (busy.current || submitting || reading || pending) return;
    setError('');
    let submittedProof;
    try { submittedProof = paymentRequestProof(paymentMethod, proof); }
    catch (failure) { setError(failure.message); fileInput.current?.focus(); return; }
    busy.current = true;
    setSubmitting(true);
    try {
      await payInvoice(invoice.ma, paymentMethod, requestKey, reference, submittedProof);
      notify('Đã gửi yêu cầu xác nhận. Hóa đơn được cập nhật sau khi trung tâm đối soát khoản thu.');
      onClose();
    } catch (failure) { setError(failure.message); }
    finally { setSubmitting(false); busy.current = false; }
  }
  return (
    <Dialog title={uiT("Xác nhận thanh toán học phí")} subtitle={`${uiT(getInvoiceTitle(invoice))} · ${invoice.tieuDe} · ${getCourseName(data, invoice.maKhoa)}`} onClose={close} size="md">
      <form onSubmit={confirmPayment}>
        <div className="sp-dialog-body sp-stack">
          <div className="sp-payment-total">
            <div>
              <span>{uiT("Số dư còn phải đóng (thanh toán 1 lần)")}</span>
              <strong>{formatCurrency(amounts.remaining)}</strong>
              <span>{uiT("Học phí:")}{' '}{formatCurrency(amounts.total)}{' '}{uiT("· Đã đóng:")}{' '}{formatCurrency(amounts.paid)}
                {paidInstallments > 0 ? uiT(" ({0} đợt)", undefined, { "0": paidInstallments }) : uiT("(chưa có đợt đóng)")}
              </span>
            </div>
            <Chip tone="amber">{uiT("Hạn:")}{' '}{formatDate(invoice.hanThanhToan)}</Chip>
          </div>
          <p className="sp-note">
            <strong>{uiT("Quy định thanh toán:")}</strong>{' '}{uiT("Cổng trực tuyến ghi nhận thanh toán")}{' '}<strong>{uiT("1 lần toàn bộ số dư còn lại")}</strong>{uiT(". Nếu phụ huynh có nhu cầu chia nhiều đợt thanh toán, vui lòng liên hệ trực tiếp quầy giáo vụ trung tâm để được hỗ trợ.")}</p>
          <SelectField label={uiT("Phương thức thanh toán")} disabled={submitting || reading || pending} value={paymentMethod} onChange={(event) => { setPaymentMethod(event.target.value); setError(''); }} options={[{ value: 'chuyenKhoan', label: 'Chuyển khoản' }, { value: 'tienMat', label: 'Thanh toán tiền mặt tại quầy' }]} />
          {paymentMethod === 'chuyenKhoan' && <>
            <PaymentAccount account={data.paymentAccount} note={transferNote(invoice, student)} notify={notify} />
            <div className="sp-payment-proof">
              <label htmlFor={fileId}>{uiT("Chứng từ chuyển khoản (Ảnh / PDF)")}{' '}<span aria-hidden="true">*</span></label>
              <p id={`${fileId}-hint`}>{uiT("Tải ảnh chụp hoặc biên lai PDF giao dịch thành công để trung tâm đối chiếu. JPG, PNG, WebP hoặc PDF, tối đa 10 MB.")}</p>
              <input ref={fileInput} id={fileId} type="file" accept={PROOF_ACCEPT} aria-required="true" aria-describedby={`${fileId}-hint`} onChange={selectProof} disabled={submitting || reading || pending} />
              {reading && <p role="status">{uiT("Đang chuẩn bị tệp chứng từ…")}</p>}
              {proof && (
                <div className="sp-payment-proof-preview">
                  {proof.mime === 'application/pdf' ? (
                    <div style={{ padding: '10px 12px', background: '#f8fafc', border: '1px solid #cbd5e1', borderRadius: 8, fontSize: 13 }}>
                      <strong>{uiT("Tệp PDF:")}</strong> {proof.name}
                    </div>
                  ) : (
                    previewUrl && <img src={previewUrl} alt={uiT("Chứng từ chuyển khoản đã chọn")} />
                  )}
                  <div>
                    <Btn variant="soft" size="sm" icon={ImagePlus} disabled={submitting || reading || pending} onClick={() => fileInput.current?.click()}>{uiT("Đổi tệp")}</Btn>
                    <Btn variant="ghost" size="sm" icon={X} disabled={submitting || reading || pending} onClick={removeProof}>{uiT("Xóa tệp")}</Btn>
                  </div>
                </div>
              )}
            </div>
            <TextField label={uiT("Mã giao dịch / thông tin đối chiếu (nếu có)")} value={reference} maxLength={150} disabled={submitting || reading || pending} onChange={(event) => setReference(event.target.value)} />
            <p className="sp-note">{uiT("Sau khi chuyển khoản, tải lên ảnh chụp hoặc biên lai PDF để trung tâm kiểm tra và xác nhận thanh toán.")}</p>
          </>}
          {paymentMethod === 'tienMat' && <p className="sp-note">{uiT("Thanh toán tại quầy. Trung tâm sẽ xác nhận sau khi nhận tiền.")}</p>}
          {pending && <p role="status">{uiT("Hóa đơn đang có yêu cầu chờ xác nhận.")}</p>}
          {error && <p className="sp-error" role="alert">{uiT(error)}</p>}
        </div>
        <div className="sp-dialog-actions"><Btn variant="ghost" disabled={submitting || reading} onClick={close}>{uiT("Đóng")}</Btn><Btn type="submit" icon={CheckCircle2} disabled={submitting || reading || pending}>{submitting ? uiT("Đang gửi…") : uiT("Gửi yêu cầu xác nhận")}</Btn></div>
      </form>
    </Dialog>
  );
}
