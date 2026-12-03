export const MAX_PROOF_SIZE = 5 * 1024 * 1024;
export const PROOF_ACCEPT = 'image/png,image/jpeg,image/webp';

const TYPES = new Set(PROOF_ACCEPT.split(','));

export function inspectPaymentProof(file, bytes) {
  if (!file || !file.size) throw new Error('Vui lòng chọn ảnh chuyển khoản.');
  if (file.size > MAX_PROOF_SIZE) throw new Error('Ảnh chuyển khoản không được vượt quá 5 MB.');
  if (!TYPES.has(file.type)) throw new Error('Vui lòng chọn ảnh JPG, PNG hoặc WebP.');
  const prefix = (...values) => values.every((value, index) => bytes[index] === value);
  const actualMime = prefix(0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a) ? 'image/png'
    : prefix(0xff, 0xd8, 0xff) ? 'image/jpeg'
      : prefix(0x52, 0x49, 0x46, 0x46) && bytes[8] === 0x57 && bytes[9] === 0x45 && bytes[10] === 0x42 && bytes[11] === 0x50 ? 'image/webp'
        : null;
  if (actualMime !== file.type) throw new Error('Tệp không phải ảnh hợp lệ. Vui lòng chọn lại ảnh JPG, PNG hoặc WebP.');
  return actualMime;
}

export async function preparePaymentProof(file) {
  if (!file || !file.size) throw new Error('Vui lòng chọn ảnh chuyển khoản.');
  if (file.size > MAX_PROOF_SIZE) throw new Error('Ảnh chuyển khoản không được vượt quá 5 MB.');
  if (!TYPES.has(file.type)) throw new Error('Vui lòng chọn ảnh JPG, PNG hoặc WebP.');
  const bytes = new Uint8Array(await file.arrayBuffer());
  const mime = inspectPaymentProof(file, bytes);
  const chunks = [];
  for (let offset = 0; offset < bytes.length; offset += 0x8000) {
    chunks.push(String.fromCharCode(...bytes.subarray(offset, offset + 0x8000)));
  }
  return { name: file.name || 'anh-chuyen-khoan', mime, content: btoa(chunks.join('')) };
}

export function paymentRequestProof(method, proof) {
  if (method !== 'chuyenKhoan') return undefined;
  if (!proof) throw new Error('Vui lòng tải ảnh chuyển khoản trước khi gửi yêu cầu.');
  return proof;
}

export function transferNote(invoice, student) {
  return [invoice.tieuDe, student?.maSo].filter(Boolean).join(' ');
}
