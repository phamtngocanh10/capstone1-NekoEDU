// Render the restored TA screens with account-scoped API data supplied on stdin.
// All API effects/mutations are disabled in this isolated test server.
import assert from 'node:assert/strict';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { createServer } from 'vite';

let input = '';
for await (const chunk of process.stdin) input += chunk;
const fixture = JSON.parse(input);
assert.ok(fixture.workspace?.staffId && fixture.workspace.classes?.length, 'Supply an actual assigned TA workspace');
assert.ok(fixture.payroll?.staff && fixture.payroll?.payroll, 'Supply the same TA own payroll response');
assert.equal(String(fixture.payroll.staff.id), String(fixture.workspace.staffId), 'Use one actor scope');
const account = fixture.account || { id: fixture.actorId, name: fixture.payroll.staff.name, role: 'Teaching Assistant', email: '', phone: '', address: '', joined: '' };
const values = new Map([['neko-auth-user', JSON.stringify(account)], ['access_token', 'isolated-render-only']]);
const previousStorage = globalThis.localStorage;
globalThis.localStorage = { getItem: key => values.get(key) ?? null, setItem: (key, value) => values.set(key, value), removeItem: key => values.delete(key) };
globalThis.__ASSISTANT_RENDER__ = {
  workspace: { data: fixture.workspace, query: '', loading: false, loadError: '', reloadData() {}, setQuery() {} },
  sessions: fixture.sessions || [], students: fixture.students || [],
  attendance: fixture.attendance || { sessions: [], selectedSession: null, attendance: null },
  notifications: fixture.notifications || { items: [], unread: 0 }, payroll: fixture.payroll,
};
const server = await createServer({ server: { middlewareMode: true, ws: false }, appType: 'custom', plugins: [{
  name: 'assistant-ui-real-account-smoke', enforce: 'pre',
  resolveId(id) { if (id === 'personal-payroll-render-hooks') return '\0personal-payroll-render-hooks'; },
  load(id) {
    const path = id.replaceAll('\\', '/');
    if (id === '\0personal-payroll-render-hooks') return `
      import {useState as state} from 'react'; export {useEffect,useRef} from 'react';
      export const useState = initial => state(initial === null ? globalThis.__ASSISTANT_RENDER__.payroll : initial);`;
    if (path.endsWith('/TeachingAssistant/layout/NguCanhTroGiang.jsx')) return `
      export const useAssistant = () => globalThis.__ASSISTANT_RENDER__.workspace;
      export const AssistantProvider = ({children}) => children;`;
    if (path.endsWith('/src/api/trogiang.js')) return `
      const f=globalThis.__ASSISTANT_RENDER__;
      export const assistantData = {getWorkspace:()=>f.workspace.data,getSupportSchedule:()=>f.sessions,
        getClassStudents:()=>f.students,getNotifications:()=>f.notifications,getGradeDraft:()=>null};
      export const getAttendanceSession=()=>f.attendance;
      export const ERROR_CODES={VERSION_CONFLICT:'PHIEN_BAN_CU',GRANT_CLOSED:'QUYEN_DA_DONG'};`;
  },
  transform(code, id) {
    const path = id.replaceAll('\\', '/');
    if (path.endsWith('/TeachingAssistant/components/shared/DungChung.jsx')) {
      return code.replace('const [data, setData] = useState(null);', 'const [data, setData] = useState(() => loader());')
        .replace('const [loading, setLoading] = useState(true);', 'const [loading, setLoading] = useState(false);');
    }
    if (path.endsWith('/Staff/PersonalPayroll.jsx')) return code.replace("from 'react';", "from 'personal-payroll-render-hooks';");
  },
}] });
try {
  const { normalizeUser, roleKey, getRoleHome } = await server.ssrLoadModule('/src/api/auth.js');
  assert.equal(normalizeUser({ id: 1, role: { code: 'TEACHING_ASSISTANT' } }).role, 'Teaching Assistant');
  assert.equal(roleKey('Teaching Assistant'), 'teachingassistant');
  assert.equal(getRoleHome('Teaching Assistant'), '/assistant/tongquan');
  assert.equal(getRoleHome('Student / Parent'), '/student/trangchu');
  assert.equal(getRoleHome('Lecturer'), '/lecturer/tongquan');
  assert.equal(getRoleHome('unknown'), null);
  const { default: Layout } = await server.ssrLoadModule('/src/components/TeachingAssistant/layout/BoCucTroGiang.jsx');
  const pages = [
    ['tongquan', 'TongQuan/index.jsx'], ['lichhotro', 'LichHoTro/index.jsx'],
    ['lophoc', 'LopDuocPhanCong/index.jsx'], [`lophoc/${fixture.workspace.classes[0].id}`, 'LopDuocPhanCong/index.jsx'],
    ['diemdanh', 'DiemDanhHoTro/index.jsx'], ['chamdiem', 'ChamDiem/index.jsx'],
    ['chamdiem/yeucau', 'ChamDiem/YeuCauCuaToi.jsx'], ['chamdiem/nhap/0', 'ChamDiem/NhapDiem.jsx'],
    ['thongbao', 'ThongBao/index.jsx'], ['thongtincanhan', 'ThongTinCaNhan/index.jsx'],
    ['bangcong', null],
  ];
  let count = 0;
  for (const [route, module] of pages) {
    const { default: Page } = await server.ssrLoadModule(module
      ? `/src/components/TeachingAssistant/components/${module}` : '/src/components/Staff/PersonalPayroll.jsx');
    const param = route.startsWith('lophoc/') ? 'lophoc/:classId' : route.startsWith('chamdiem/nhap/') ? 'chamdiem/nhap/:grantId' : route;
    const html = renderToStaticMarkup(React.createElement(MemoryRouter, { initialEntries: [`/assistant/${route}`] },
      React.createElement(Routes, null, React.createElement(Route, { path: '/assistant', element: React.createElement(Layout) },
        React.createElement(Route, { path: param, element: React.createElement(Page) })))));
    assert.ok(html.includes('app-shell ta-shell'), `Original TA shell missing at ${route}`);
    for (const menu of ['tongquan', 'lichhotro', 'lophoc', 'diemdanh', 'chamdiem', 'bangcong']) assert.ok(html.includes(`/assistant/${menu}`), `Missing menu ${menu}`);
    assert.ok(!/Nekoedudulieu|USER_WORKBOOK|HoaDon_HocPhi|DanhSachLop_LichHoc|NaN|ta-demo-note/.test(html), `Internal banner/value at ${route}`);
    if (route === 'lophoc') assert.ok(html.includes(fixture.workspace.classes[0].name), 'Actual assigned class must appear');
    if (route === 'bangcong') {
      assert.ok(html.includes('Xuất bảng công') && html.includes('type="month"'), 'Month selector and export missing');
      assert.ok(!/Duyệt công|Chốt lương|Xác nhận đã trả lương/.test(html), 'Staff cannot approve/pay own work');
    }
    count++;
  }
  console.log(`PASS: ${count} original TA/personal-payroll screens render with one real actor scope; six menus, role normalization/home routing, no import banner or self-approval controls.`);
} finally {
  await server.close();
  delete globalThis.__ASSISTANT_RENDER__;
  if (previousStorage === undefined) delete globalThis.localStorage;
  else globalThis.localStorage = previousStorage;
}
