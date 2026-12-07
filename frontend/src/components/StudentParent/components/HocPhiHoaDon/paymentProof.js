export const MAX_PROOF_SIZE = 10 * 1024 * 1024;
export const PROOF_ACCEPT = 'image/png,image/jpeg,image/webp,application/pdf';

const TYPES = new Set(PROOF_ACCEPT.split(','));

export function inspectPaymentProof(file, bytes) {
  if (!file || !file.size) throw new Error('Vui lòng chọn chứng từ chuyển khoản (ảnh hoặc PDF).');
  if (file.size > MAX_PROOF_SIZE) throw new Error('Tệp chứng từ không được vượt quá 10 MB.');
  if (!TYPES.has(file.type)) throw new Error('Vui lòng chọn ảnh JPG, PNG, WebP hoặc tài liệu PDF.');
  const prefix = (...values) => values.every((value, index) => bytes[index] === value);
  const actualMime = prefix(0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a) ? 'image/png'
    : prefix(0xff, 0xd8, 0xff) ? 'image/jpeg'
      : prefix(0x52, 0x49, 0x46, 0x46) && bytes[8] === 0x57 && bytes[9] === 0x45 && bytes[10] === 0x42 && bytes[11] === 0x50 ? 'image/webp'
        : prefix(0x25, 0x50, 0x44, 0x46, 0x2d) ? 'application/pdf'
          : null;
  if (actualMime !== file.type) throw new Error('Tệp không đúng định dạng ảnh (JPG, PNG, WebP) hoặc PDF hợp lệ.');
  return actualMime;
}

export async function preparePaymentProof(file) {
  if (!file || !file.size) throw new Error('Vui lòng chọn chứng từ chuyển khoản (ảnh hoặc PDF).');
  if (file.size > MAX_PROOF_SIZE) throw new Error('Tệp chứng từ không được vượt quá 10 MB.');
  if (!TYPES.has(file.type)) throw new Error('Vui lòng chọn ảnh JPG, PNG, WebP hoặc tài liệu PDF.');
  const bytes = new Uint8Array(await file.arrayBuffer());
  const mime = inspectPaymentProof(file, bytes);
  const chunks = [];
  for (let offset = 0; offset < bytes.length; offset += 0x8000) {
    chunks.push(String.fromCharCode(...bytes.subarray(offset, offset + 0x8000)));
  }
  return { name: file.name || (mime === 'application/pdf' ? 'chung-tu-chuyen-khoan.pdf' : 'anh-chuyen-khoan'), mime, content: btoa(chunks.join('')) };
}

export function paymentRequestProof(method, proof) {
  if (method !== 'chuyenKhoan') return undefined;
  if (!proof) throw new Error('Vui lòng tải chứng từ chuyển khoản (ảnh hoặc PDF) trước khi gửi yêu cầu.');
  return proof;
}

export function transferNote(invoice, student) {
  return [invoice.tieuDe, student?.maSo].filter(Boolean).join(' ');
}
