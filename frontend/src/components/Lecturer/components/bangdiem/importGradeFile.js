export const GRADE_HEADERS = ['Mã học viên', 'Họ và tên', 'Nghe', 'Đọc', 'Nói', 'Viết'];

const normalize = value => String(value ?? '').normalize('NFC').trim().toLocaleLowerCase('vi');
const wrongTemplate = 'File không đúng mẫu bảng điểm. Cần các cột: Mã học viên, Họ và tên, Nghe, Đọc, Nói, Viết ở dòng đầu. Hãy tải mẫu điểm của lớp, điền điểm rồi tải lại.';

export async function readGradeFile(buffer, roster) {
  const [{ default: JSZip }, excel] = await Promise.all([import('jszip'), import('exceljs')]);
  const workbook = new (excel.Workbook || excel.default.Workbook)();
  try {
    const zip = await JSZip.loadAsync(buffer);
    Object.keys(zip.files).filter(name => name.startsWith('xl/drawings/')).forEach(name => zip.remove(name));
    await workbook.xlsx.load(await zip.generateAsync({ type: 'uint8array' }), {
      ignoreNodes: ['drawing', 'legacyDrawing', 'legacyDrawingHF', 'picture'],
    });
  } catch {
    throw new Error('Không đọc được tệp Excel. Hãy lưu lại dạng .xlsx hoặc dùng mẫu điểm của lớp.');
  }
  const candidates = workbook.worksheets.map(sheet => ({
    sheet,
    columns: GRADE_HEADERS.map(label => sheet.getRow(1).values.findIndex(value => normalize(value) === normalize(label))),
  })).filter(({ columns }) => columns.every(index => index > 0));
  const selected = candidates.find(({ sheet }) => sheet.name === 'Bảng điểm') || (candidates.length === 1 ? candidates[0] : null);
  if (!selected) throw new Error(candidates.length > 1 ? 'File có nhiều bảng điểm. Hãy đặt tên sheet cần nhập là “Bảng điểm”.' : wrongTemplate);
  const { sheet, columns: [idColumn, nameColumn, ...scoreColumns] } = selected;
  if (sheet.rowCount > 1000) throw new Error('Tệp vượt quá 1000 dòng. Hãy tách thành tệp nhỏ hơn.');
  const parsed = [];
  const seen = new Set();
  sheet.eachRow((row, number) => {
    if (number === 1) return;
    const code = row.getCell(idColumn).text.trim();
    if (!code && scoreColumns.every(column => row.getCell(column).value === null)) return;
    const student = roster.find(item => item.code && normalize(item.code) === normalize(code)) || roster.find(item => String(item.id) === code);
    const studentId = student ? String(student.id) : code;
    const scores = scoreColumns.map(column => {
      const value = row.getCell(column).value;
      return value === null ? '' : typeof value === 'number' ? value : NaN;
    });
    let problem = '';
    if (!student) problem = 'Mã HV không có trong lớp';
    else if (seen.has(studentId)) problem = 'Trùng mã học viên';
    else if (!scores.every(value => typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= 10 && (value * 2) % 1 === 0)) problem = 'Điểm phải từ 0 đến 10, bước 0.5';
    seen.add(studentId);
    parsed.push({ number, studentId, name: student?.name ?? row.getCell(nameColumn).text, scores, problem });
  });
  if (!parsed.length) throw new Error('Không có dòng dữ liệu trong tệp. Hãy điền điểm vào mẫu trước khi tải lên.');
  return parsed;
}
