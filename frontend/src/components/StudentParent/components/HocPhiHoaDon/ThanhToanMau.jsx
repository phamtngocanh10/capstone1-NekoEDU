import { useEffect, useId, useRef, useState } from 'react';
import { CheckCircle2, Copy, ImagePlus, X } from 'lucide-react';
import { Btn, Chip, SelectField, TextField } from '../../../../common/ui/index';
import { paymentAccountQrSource } from '../../../../api/studentPortal';
import { useStudentParent } from '../../layout/NguCanhHocVien';
import { getInvoiceAmounts, getInvoiceTitle } from '../../data/xuLyDuLieu';
import { Dialog } from '../shared/DungChung';
import { formatDate, formatCurrency, getCourseName } from '../shared/tienIch';
import { paymentRequestProof, preparePaymentProof, PROOF_ACCEPT, transferNote } from './paymentProof';

export function PaymentAccount({ account, note, notify }) {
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
    return <p className="sp-note" role="status">Chưa có thông tin tài khoản nhận học phí. Vui lòng liên hệ trung tâm trước khi chuyển khoản.</p>;
  }
  return <section className="sp-payment-account" aria-label="Tài khoản nhận học phí">
    <div className="sp-payment-account-details">
      <h3>Tài khoản nhận học phí</h3>
      <dl>
        <div><dt>Ngân hàng</dt><dd>{account.bankName}</dd></div>
        <div><dt>Chủ tài khoản</dt><dd>{account.accountHolder}</dd></div>
        <div><dt>Số tài khoản</dt><dd className="sp-payment-copy"><strong>{account.accountNumber}</strong><Btn size="xs" variant="ghost" icon={Copy} aria-label="Sao chép số tài khoản" onClick={() => copy(account.accountNumber)}>Sao chép</Btn></dd></div>
        {note && <div><dt>Nội dung chuyển khoản</dt><dd className="sp-payment-copy"><span>{note}</span><Btn size="xs" variant="ghost" icon={Copy} aria-label="Sao chép nội dung chuyển khoản" onClick={() => copy(note)}>Sao chép</Btn></dd></div>}
      </dl>
    </div>
    {account.qrImagePath && <div className="sp-payment-account-qr">
      {qrUrl ? <><img src={qrUrl} alt={`Mã QR chuyển khoản đến ${account.accountHolder}, ${account.bankName}`} /><div className="sp-payment-qr-actions"><a href={qrUrl} target="_blank" rel="noreferrer">Xem mã QR</a><a href={qrUrl} download="Ma-QR-hoc-phi.jpg">Tải mã QR</a></div></>
        : !qrError && <p role="status">Đang tải mã QR…</p>}
      {qrError && <p role="status">{qrError}</p>}
    </div>}
  </section>;
}

export default function PaymentRequestModal({ invoice, onClose }) {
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
    <Dialog title="Xác nhận thanh toán học phí" subtitle={`${getInvoiceTitle(invoice)} · ${invoice.tieuDe} · ${getCourseName(data, invoice.maKhoa)}`} onClose={close} size="md">
      <form onSubmit={confirmPayment}>
        <div className="sp-dialog-body sp-stack">
          <div className="sp-payment-total">
            <div>
              <span>Số dư còn phải đóng (thanh toán 1 lần)</span>
              <strong>{formatCurrency(amounts.remaining)}</strong>
              <span>
                Học phí: {formatCurrency(amounts.total)} · Đã đóng: {formatCurrency(amounts.paid)}
                {paidInstallments > 0 ? ` (${paidInstallments} đợt)` : ' (chưa có đợt đóng)'}
              </span>
            </div>
            <Chip tone="amber">Hạn: {formatDate(invoice.hanThanhToan)}</Chip>
          </div>
          <p className="sp-note">
            <strong>Quy định thanh toán:</strong> Cổng trực tuyến ghi nhận thanh toán <strong>1 lần toàn bộ số dư còn lại</strong>. Nếu phụ huynh có nhu cầu chia nhiều đợt thanh toán, vui lòng liên hệ trực tiếp quầy giáo vụ trung tâm để được hỗ trợ.
          </p>
          <SelectField label="Phương thức thanh toán" disabled={submitting || reading || pending} value={paymentMethod} onChange={(event) => { setPaymentMethod(event.target.value); setError(''); }} options={[{ value: 'chuyenKhoan', label: 'Chuyển khoản' }, { value: 'tienMat', label: 'Thanh toán tiền mặt tại quầy' }]} />
          {paymentMethod === 'chuyenKhoan' && <>
            <PaymentAccount account={data.paymentAccount} note={transferNote(invoice, student)} notify={notify} />
            <div className="sp-payment-proof">
              <label htmlFor={fileId}>Chứng từ chuyển khoản (Ảnh / PDF) <span aria-hidden="true">*</span></label>
              <p id={`${fileId}-hint`}>Tải ảnh chụp hoặc biên lai PDF giao dịch thành công để trung tâm đối chiếu. JPG, PNG, WebP hoặc PDF, tối đa 10 MB.</p>
              <input ref={fileInput} id={fileId} type="file" accept={PROOF_ACCEPT} aria-required="true" aria-describedby={`${fileId}-hint`} onChange={selectProof} disabled={submitting || reading || pending} />
              {reading && <p role="status">Đang chuẩn bị tệp chứng từ…</p>}
              {proof && (
                <div className="sp-payment-proof-preview">
                  {proof.mime === 'application/pdf' ? (
                    <div style={{ padding: '10px 12px', background: '#f8fafc', border: '1px solid #cbd5e1', borderRadius: 8, fontSize: 13 }}>
                      <strong>Tệp PDF:</strong> {proof.name}
                    </div>
                  ) : (
                    previewUrl && <img src={previewUrl} alt="Chứng từ chuyển khoản đã chọn" />
                  )}
                  <div>
                    <Btn variant="soft" size="sm" icon={ImagePlus} disabled={submitting || reading || pending} onClick={() => fileInput.current?.click()}>Đổi tệp</Btn>
                    <Btn variant="ghost" size="sm" icon={X} disabled={submitting || reading || pending} onClick={removeProof}>Xóa tệp</Btn>
                  </div>
                </div>
              )}
            </div>
            <TextField label="Mã giao dịch / thông tin đối chiếu (nếu có)" value={reference} maxLength={150} disabled={submitting || reading || pending} onChange={(event) => setReference(event.target.value)} />
            <p className="sp-note">Sau khi chuyển khoản, tải lên ảnh chụp hoặc biên lai PDF để trung tâm kiểm tra và xác nhận thanh toán.</p>
          </>}
          {paymentMethod === 'tienMat' && <p className="sp-note">Thanh toán tại quầy. Trung tâm sẽ xác nhận sau khi nhận tiền.</p>}
          {pending && <p role="status">Hóa đơn đang có yêu cầu chờ xác nhận.</p>}
          {error && <p className="sp-error" role="alert">{error}</p>}
        </div>
        <div className="sp-dialog-actions"><Btn variant="ghost" disabled={submitting || reading} onClick={close}>Đóng</Btn><Btn type="submit" icon={CheckCircle2} disabled={submitting || reading || pending}>{submitting ? 'Đang gửi…' : 'Gửi yêu cầu xác nhận'}</Btn></div>
      </form>
    </Dialog>
  );
}
