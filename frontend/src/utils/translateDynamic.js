import vi from '../locales/vi.json'
import en from '../locales/en.json'

const normalize = value => value.normalize('NFC').trim().replace(/\s+/g, ' ')
const escape = value => value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
const interpolate = (text, values) => text.replace(/\{(\w+)\}/g, (match, key) => values[key] ?? match)
function numericSlot(source, next) {
  return /^\s*(?:%|(?:lớp|học viên|HV|GV|ca|buổi|ngày|tuần|tháng|năm|điểm|giờ|phút|hồ sơ|khách|tệp)(?=\s|[.,;:)]|$))/iu.test(next)
    || /^(?:Quý|Tuần|Tháng) \{\w+\}(?:$|\s*[–/])/u.test(source)
}
const pairs = Object.keys(vi).map(key => [normalize(vi[key]), en[key] ?? vi[key]])
const exact = new Map(pairs)
for (const key of Object.keys(vi)) {
  if (vi[key] !== key && en[key] != null) exact.set(normalize(key), en[key])
}
const folded = new Map(pairs.filter(([source]) => source !== source.toLocaleUpperCase('vi')).map(([source, target]) => [source.toLocaleLowerCase('vi'), target]))
// Only these parameters contain generated system prose. Names and user text
// in every other template are kept verbatim.
const nestedSlots = new Map([
  ['Đã khôi phục quyền mặc định của {0}', [0]],
  ['Đã lưu phân quyền cho vai trò {0}', [0]],
  ['Độ chính xác thực tế đạt {0}% (sai số {1}%) · {2}', [2]],
  ['Nguy cơ ước tính {0}% · {1}', [1]],
  ['Học phí {0}', [0]],
  ['Quy tắc hỗ trợ: {0}. Đây là chỉ báo kiểm tra, không phải xác suất nghỉ học.', [0]],
  ['Khẩn cấp: {0} Cần rà soát cắt giảm chi phí biến đổi và tăng tốc thu hồi công nợ quá hạn ngay.', [0]],
  ['{0} Nên siết kiểm soát khoản chi mới và thúc đẩy đối soát các khoản thu đang chờ xác nhận.', [0]],
])
const templates = pairs.filter(([source]) => /\{\w+\}/.test(source)).map(([source, target]) => {
  const keys = []
  const parts = source.split(/(\{\w+\})/g)
  const pattern = parts.map((part, index) => {
    if (!/^\{\w+\}$/.test(part)) return escape(part)
    keys.push(part.slice(1, -1))
    return numericSlot(source, parts[index + 1]) ? '([+−-]?\\d[\\d.,/\\s–-]*?)' : '([\\s\\S]*?)'
  }).join('')
  return { source, target, keys, fixed: parts.filter(part => !/^\{\w+\}$/u.test(part)), pattern: new RegExp(`^${pattern}$`, 'u'), specificity: source.replace(/\{\w+\}/g, '').length }
}).filter(item => item.specificity >= 4).sort((a, b) => b.specificity - a.specificity)

const days = { T2: 'Mon', T3: 'Tue', T4: 'Wed', T5: 'Thu', T6: 'Fri', T7: 'Sat', CN: 'Sun' }
const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const number = '[+−-]?\\d[\\d.,]*'
const units = new RegExp(`^(${number})\\s*(HV mới|học viên mới|HV|học viên|lớp học|lớp|GV|giáo viên|ca|tr|triệu|tỷ|buổi|giờ|phút)(/tuần)?$`, 'iu')
const unitLabels = { 'hv mới': ['new student', 'new students'], 'học viên mới': ['new student', 'new students'], hv: ['student', 'students'], 'học viên': ['student', 'students'], 'lớp học': ['class', 'classes'], lớp: ['class', 'classes'], gv: ['teacher', 'teachers'], 'giáo viên': ['teacher', 'teachers'], ca: ['case', 'cases'], buổi: ['session', 'sessions'], giờ: ['hour', 'hours'], phút: ['minute', 'minutes'] }

function structured(text, options) {
  const classStatus = /^(.+) · (Đang mở|Sắp khai giảng|Đã kết thúc)$/u.exec(text)
  if (classStatus) return `${classStatus[1]} · ${exact.get(classStatus[2]) ?? classStatus[2]}`
  const weekday = /^(Thứ (?:[2-7]|Hai|Ba|Tư|Năm|Sáu|Bảy)|Chủ nhật)(,\s*\d{1,2}\/\d{1,2}(?:\/\d{4})?)?(\s*·\s*\d{1,2}:\d{2}\s*[–-]\s*\d{1,2}:\d{2})?$/iu.exec(text)
  if (weekday) {
    const names = { 'thứ hai': 'Monday', 'thứ ba': 'Tuesday', 'thứ tư': 'Wednesday', 'thứ năm': 'Thursday', 'thứ sáu': 'Friday', 'thứ bảy': 'Saturday', 'chủ nhật': 'Sunday', 'thứ 2': 'Monday', 'thứ 3': 'Tuesday', 'thứ 4': 'Wednesday', 'thứ 5': 'Thursday', 'thứ 6': 'Friday', 'thứ 7': 'Saturday' }
    return `${names[weekday[1].toLocaleLowerCase('vi')]}${weekday[2] ?? ''}${weekday[3] ?? ''}`
  }
  const money = /^([+−-]?\d[\d.,]*)\s*(?:đ|₫|VNĐ|VND)(?:\s*\/\s*(giờ|tháng))?$/u.exec(text)
  if (money) {
    const sign = /^[+−-]/u.exec(money[1])?.[0] ?? ''
    let amount = money[1].replace(/^[+−-]/u, '')
    if (/^\d{1,3}(?:[.,]\d{3})+$/u.test(amount)) amount = amount.replace(/[.,]/gu, '')
    else if (amount.includes('.') && amount.includes(',')) {
      amount = amount.lastIndexOf(',') > amount.lastIndexOf('.') ? amount.replaceAll('.', '').replace(',', '.') : amount.replaceAll(',', '')
    } else amount = amount.replace(',', '.')
    const suffix = money[2] === 'giờ' ? '/hour' : money[2] === 'tháng' ? '/month' : ''
    return `${sign}${Number(amount).toLocaleString('en-US', { maximumFractionDigits: 2 })} VND${suffix}`
  }
  let match = units.exec(text)
  if (match) {
    const [, amount, rawUnit, weekly] = match, unit = rawUnit.toLocaleLowerCase('vi')
    const numeric = amount.replace(',', '.')
    if (unit === 'tr' || unit === 'triệu') return `${numeric}M`
    if (unit === 'tỷ') return `${numeric}B`
    const labels = unitLabels[unit]
    return `${amount} ${labels[Number(numeric) === 1 ? 0 : 1]}${weekly ? '/week' : ''}`
  }
  if ((match = /^Quý\s+([1-4])((?:\/\d{4}|\s*\([\d/–−\s-]+\))?)$/iu.exec(text))) return `Q${match[1]}${match[2]}`
  if ((match = /^Tuần\s+(\d+(?:\/\d{1,2})?)((?:\s*[–−-]\s*\d{1,2}\/\d{1,2}\/\d{4})?)$/iu.exec(text))) return `Week ${match[1]}${match[2]}`
  if ((match = /^Tháng\s+(\d{1,2}(?:\/\d{2,4})?)$/iu.exec(text))) return `Month ${match[1]}`
  if ((match = /^Chi\s*\/\s*Thu\s+([\d.,]+%)$/iu.exec(text))) return `Expense/Income ${match[1]}`
  if ((match = /^Còn\s+(\d+)(?:\s+(?:chỗ|suất))?$/iu.exec(text))) return `Open: ${match[1]}`
  // Recognize the ENTIRE schedule or month range. T6–T9 means Jun–Sep;
  // partial token replacement would incorrectly produce "Fri–T9".
  if (/^T(?:[1-9]|1[0-2])\s*[–−-]\s*T(?:[1-9]|1[0-2])$/u.test(text)) {
    const tokens = text.match(/\d+/g).map(Number)
    if (options.kind === 'month' || tokens.some(value => value > 7 || value === 1)) return `${months[tokens[0] - 1]}–${months[tokens[1] - 1]}`
  }
  if (/^(?:T[2-7]|CN)(?:\s*[–−-]\s*(?:T[2-7]|CN))*(?:\s*·\s*\d{1,2}:\d{2}(?:\s*[–−-]\s*\d{1,2}:\d{2})?)?$/u.test(text)) {
    return text.replace(/T[2-7]|CN/g, token => days[token])
  }
  return null
}

/** Translate display text only. Never pass request objects, names or free text.
 * Unknown sentences are preserved. Matching is always exact or fully anchored;
 * individual words inside arbitrary sentences are never replaced.
 */
export function translateDynamic(value, language = 'vi', options = {}) {
  if (typeof value !== 'string' || !value.trim()) return value
  const source = normalize(value)
  // Match only display labels and filter counts. Preserve the exact role enum.
  const teacher = source === 'LECTURER' ? null : /^Lecturer(s)?( \(\d+\))?$/iu.exec(source)
  if (teacher) {
    const dictionary = language === 'en' ? en : vi
    const label = dictionary[teacher[1] ? 'roles.teachers' : 'roles.teacher']
    return `${label}${teacher[2] ?? ''}`
  }
  if (language !== 'en') return vi[value] ?? value
  const depth = options.depth ?? 0
  if (depth > 4) return value
  const direct = exact.get(source)
  if (direct != null) return direct
  const formatted = structured(source, options)
  if (formatted != null) return formatted
  for (const template of templates) {
    if (!template.fixed.every(part => source.includes(part))) continue
    const match = template.pattern.exec(source)
    if (!match) continue
    const fieldPrompt = /^(Vui lòng (nhập|chọn)|Thiếu trường)/u.test(template.source)
    const values = Object.fromEntries(template.keys.map((key, index) => {
      const captured = match[index + 1]
      // Format numbers, dates, units and period labels within a known sentence.
      // Every other capture (including a student's/class's name) stays intact.
      const typed = structured(captured, options)
      const nested = nestedSlots.get(template.source)?.includes(index)
      return [key, fieldPrompt ? (folded.get(captured.toLocaleLowerCase('vi')) ?? captured).replace(/^./u, character => character.toLocaleLowerCase('en')) : nested ? translateDynamic(captured, language, { depth: depth + 1 }) : typed ?? captured]
    }))
    return interpolate(template.target, values)
  }
  // AI explanations consist of independently generated clauses. Each clause
  // must itself match a complete phrase; this is not fragment replacement.
  const separator = source.includes(' · ') ? ' · ' : source.includes('; ') ? '; ' : null
  if (separator && !options.singleClause) {
    const parts = source.split(separator)
    const translated = parts.map(part => translateDynamic(part, language, { ...options, singleClause: true, depth: depth + 1 }))
    if (translated.every((part, index) => part !== parts[index] || !/[À-ỹ]/u.test(part))) return translated.join(separator)
  }
  return value
}

export default translateDynamic
