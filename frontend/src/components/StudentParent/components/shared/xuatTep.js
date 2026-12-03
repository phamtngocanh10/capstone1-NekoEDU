import { formatDate, todayISO } from './dinhDang.js';

function downloadBlob(filename, content, mimeType) {
  const objectUrl = URL.createObjectURL(new Blob([content], { type: mimeType }));
  const link = document.createElement('a');
  link.href = objectUrl;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
}

// Kết xuất chữ tiếng Việt bằng canvas rồi đóng gói thành PDF, không cần máy chủ.
export function downloadPdfReport(filename, title, lines) {
  const canvas = document.createElement('canvas');
  canvas.width = 1240;
  canvas.height = 1754;
  const canvasContext = canvas.getContext('2d');
  const pages = [];
  let position = 0;
  function startPage() {
    canvasContext.fillStyle = '#ffffff';
    canvasContext.fillRect(0, 0, canvas.width, canvas.height);
    canvasContext.fillStyle = '#167c83';
    canvasContext.font = 'bold 28px Arial';
    canvasContext.fillText('NEKO EDU · STUDENT / PARENT', 84, 90);
    canvasContext.fillStyle = '#203445';
    canvasContext.font = 'bold 32px Arial';
    canvasContext.fillText(title.slice(0, 65), 84, 155);
    canvasContext.font = '22px Arial';
    canvasContext.fillStyle = '#4c6274';
    canvasContext.fillText('Thông tin từ hồ sơ trung tâm · NEKO EDU', 84, 200);
    position = 275;
    canvasContext.fillStyle = '#203445';
    canvasContext.font = '25px Arial';
  }
  function savePage() {
    canvasContext.font = '19px Arial';
    canvasContext.fillStyle = '#4c6274';
    canvasContext.fillText(`${formatDate(todayISO())}  ·  Trang ${pages.length + 1}`, 84, 1685);
    const imageData = atob(canvas.toDataURL('image/jpeg', 0.94).split(',')[1]);
    pages.push(Uint8Array.from(imageData, (character) => character.charCodeAt(0)));
  }
  startPage();
  for (const content of lines) {
    for (const paragraph of String(content ?? '').split('\n')) {
      let line = '';
      const wrappedLines = [];
      for (const word of paragraph.split(/\s+/)) {
        if (canvasContext.measureText(`${line} ${word}`).width > 1060 && line) {
          wrappedLines.push(line);
          line = word;
        } else line = `${line} ${word}`.trim();
      }
      wrappedLines.push(line);
      for (const textLine of wrappedLines) {
        if (position > 1580) {
          savePage();
          startPage();
        }
        canvasContext.fillText(textLine, 84, position);
        position += 40;
      }
      position += 12;
    }
  }
  savePage();

  const encoder = new TextEncoder();
  const chunks = [];
  const objectOffsets = [0];
  let byteLength = 0;
  const append = (content) => {
    const part = typeof content === 'string' ? encoder.encode(content) : content;
    chunks.push(part);
    byteLength += part.length;
  };
  function appendPdfObject(id, content, imageData) {
    objectOffsets[id] = byteLength;
    append(`${id} 0 obj\n${content}`);
    if (imageData) {
      append('\nstream\n');
      append(imageData);
      append('\nendstream');
    }
    append('\nendobj\n');
  }
  append('%PDF-1.4\n');
  appendPdfObject(1, '<< /Type /Catalog /Pages 2 0 R >>');
  appendPdfObject(
    2,
    `<< /Type /Pages /Count ${pages.length} /Kids [${pages.map((_, index) => `${3 + index * 3} 0 R`).join(' ')}] >>`
  );
  pages.forEach((imageData, index) => {
    const id = 3 + index * 3;
    const drawingCommands = encoder.encode('q 595 0 0 842 0 0 cm /Anh Do Q');
    appendPdfObject(
      id,
      `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /XObject << /Anh ${id + 1} 0 R >> >> /Contents ${id + 2} 0 R >>`
    );
    appendPdfObject(
      id + 1,
      `<< /Type /XObject /Subtype /Image /Width 1240 /Height 1754 /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${imageData.length} >>`,
      imageData
    );
    appendPdfObject(id + 2, `<< /Length ${drawingCommands.length} >>`, drawingCommands);
  });
  const xrefOffset = byteLength;
  append(`xref\n0 ${objectOffsets.length}\n0000000000 65535 f \n`);
  for (const offset of objectOffsets.slice(1))
    append(`${String(offset).padStart(10, '0')} 00000 n \n`);
  append(
    `trailer\n<< /Size ${objectOffsets.length} /Root 1 0 R >>\nstartxref\n${xrefOffset}\n%%EOF`
  );
  downloadBlob(
    filename.toLowerCase().endsWith('.pdf') ? filename : `${filename}.pdf`,
    new Blob(chunks),
    'application/pdf'
  );
}

export async function downloadMaterial(file) {
  const { downloadPortalFile } = await import('../../../../api/studentPortal');
  return downloadPortalFile(file);
}

export function exportCalendar(sessions, courses) {
  const escapeCalendarText = (text) =>
    String(text)
      .replace(/\\/g, '\\\\')
      .replace(/\n/g, '\\n')
      .replace(/[,;]/g, (character) => `\\${character}`);
  const formatCalendarTimestamp = (date, time) =>
    new Date(`${date}T${time}:00+07:00`)
      .toISOString()
      .replace(/[-:]/g, '')
      .replace(/\.\d{3}/, '');
  const lines = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//NEKO EDU//Student Parent//VI',
    'CALSCALE:GREGORIAN',
  ];
  for (const session of sessions.filter((session) => session.trangThai !== 'daHuy')) {
    const course = courses.find((course) => course.ma === session.maKhoa);
    lines.push(
      'BEGIN:VEVENT',
      `UID:${session.ma}@neko.edu.local`,
      `DTSTAMP:${formatCalendarTimestamp(todayISO(), '00:00')}`,
      `DTSTART:${formatCalendarTimestamp(session.ngay, session.batDau)}`,
      `DTEND:${formatCalendarTimestamp(session.ngay, session.ketThuc)}`,
      `SUMMARY:${escapeCalendarText(course?.ten || 'Buổi học')}`,
      `LOCATION:${escapeCalendarText(session.phong)}`,
      `DESCRIPTION:${escapeCalendarText(`${session.giangVien}. ${session.noiDung}`)}`,
      'END:VEVENT'
    );
  }
  lines.push('END:VCALENDAR');
  const foldedCalendar = lines
    .map((line) => {
      // Dòng ICS dài được gấp bằng CRLF + dấu cách theo định dạng iCalendar.
      const characters = [...line];
      const segments = [];
      while (characters.length) segments.push(characters.splice(0, 24).join(''));
      return segments.join('\r\n ');
    })
    .join('\r\n');
  downloadBlob('lich-hoc-neko.ics', `${foldedCalendar}\r\n`, 'text/calendar;charset=utf-8');
}
