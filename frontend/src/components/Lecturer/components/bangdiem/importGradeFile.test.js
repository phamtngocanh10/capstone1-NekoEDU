import test from 'node:test';
import assert from 'node:assert/strict';
import ExcelJS from 'exceljs';
import JSZip from 'jszip';
import { GRADE_HEADERS, readGradeFile } from './importGradeFile.js';

const roster = [{ id: '42', code: 'HS001', name: 'Học viên thử' }];
async function workbook(rows, headers = GRADE_HEADERS) {
  const book = new ExcelJS.Workbook();
  const sheet = book.addWorksheet('Bảng điểm');
  sheet.addRow(headers);
  rows.forEach(row => sheet.addRow(row));
  return book.xlsx.writeBuffer();
}

test('reads public student codes and preserves numeric scores', async () => {
  const rows = await readGradeFile(await workbook([['HS001', 'Tên', 8, 7.5, 9, 0]]), roster);
  assert.equal(rows[0].studentId, '42');
  assert.equal(rows[0].problem, '');
  assert.deepEqual(rows[0].scores, [8, 7.5, 9, 0]);
});

test('ignores unsupported drawings while retaining grade cells', async () => {
  const zip = await JSZip.loadAsync(await workbook([['42', 'Tên', 8, 7.5, 9, 8.5]]));
  zip.file('xl/drawings/drawing1.xml', '<unsupported/>');
  zip.file('xl/drawings/_rels/drawing1.xml.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/image1.png"/></Relationships>');
  const rows = await readGradeFile(await zip.generateAsync({ type: 'uint8array' }), roster);
  assert.equal(rows[0].problem, '');
  assert.deepEqual(rows[0].scores, [8, 7.5, 9, 8.5]);
});

test('rejects non-grade workbooks with a useful message', async () => {
  await assert.rejects(readGradeFile(await workbook([['TC01', 'Login']], ['Test case', 'Description']), roster), /không đúng mẫu bảng điểm/);
});

test('flags duplicate students, outsiders, and invalid scores', async () => {
  const rows = await readGradeFile(await workbook([
    ['HS001', 'Tên', 8.25, 7, 9, 8],
    ['42', 'Tên', 8, 7, 9, 8],
    ['HS999', 'Khác', 8, 7, 9, 8],
  ]), roster);
  assert.match(rows[0].problem, /bước 0.5/);
  assert.match(rows[1].problem, /Trùng/);
  assert.match(rows[2].problem, /không có trong lớp/);
});
