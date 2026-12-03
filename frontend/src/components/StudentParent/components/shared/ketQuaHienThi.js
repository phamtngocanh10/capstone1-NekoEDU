// Old imports appended an audit suffix to the recorded teacher comment. Keep
// the original comment intact and omit only that exact internal suffix in views.
export function resultComment(value) {
  return String(value ?? '').replace(/;\s*nguồn\s+[^;\r\n]+;\s*nhập Excel,\s*không có người ghi gốc\s*$/iu, '').trim();
}

export function resultTitle(value) {
  // The centre confirmed that this annotation in the supplied titles was a typo.
  return String(value ?? '').replace(/\s*\(mô phỏng\)/giu, '').trim();
}

export function presentResult(result) {
  return { ...result, tieuDe: resultTitle(result.tieuDe), nhanXet: resultComment(result.nhanXet) };
}
