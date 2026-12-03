import assert from 'node:assert/strict';
import { createServer } from 'vite';

let effect;
let reference;
let answer = false;
let confirmations = 0;
let unload;
const calls = [];
const navigator = { push: (...args) => calls.push(['push', ...args]), replace: (...args) => calls.push(['replace', ...args]) };
const originalPush = navigator.push;
const originalReplace = navigator.replace;
const previousWindow = globalThis.window;
globalThis.window = { confirm() { confirmations++; return answer; }, addEventListener(name, callback) { if (name === 'beforeunload') unload = callback; }, removeEventListener(name, callback) { if (name === 'beforeunload' && unload === callback) unload = null; } };
globalThis.__TA_NAV_HOOKS__ = { useEffect(callback) { effect = callback; }, useRef(value) { return reference ??= { current: value }; }, useContext() { return { navigator }; } };
const server = await createServer({ server: { middlewareMode: true, ws: false }, appType: 'custom', plugins: [{
  name: 'assistant-navigation-controlled-hooks', enforce: 'pre',
  resolveId(id) { if (id === 'assistant-navigation-hooks') return '\0assistant-navigation-hooks'; },
  load(id) { if (id === '\0assistant-navigation-hooks') return 'export const {useEffect,useRef,useContext}=globalThis.__TA_NAV_HOOKS__;'; },
  transform(code, id) { if (id.replaceAll('\\', '/').endsWith('/TeachingAssistant/components/shared/useBaoVeThayDoi.js')) return code.replace("from 'react';", "from 'assistant-navigation-hooks';"); },
}] });
try {
  const { default: guard } = await server.ssrLoadModule('/src/components/TeachingAssistant/components/shared/useBaoVeThayDoi.js');
  guard(false);
  let cleanup = effect();
  navigator.push('/assistant/lichhotro');
  assert.equal(calls.length, 1); assert.equal(confirmations, 0);
  guard(true);
  navigator.push('/assistant/lophoc');
  navigator.replace('/assistant/tongquan');
  assert.equal(calls.length, 1, 'Cancel must preserve the current route');
  assert.equal(confirmations, 2);
  let prevented = false;
  const event = { preventDefault() { prevented = true; } };
  unload(event); assert.equal(prevented, true); assert.equal(event.returnValue, '');
  answer = true;
  navigator.push('/assistant/lophoc');
  assert.equal(calls.length, 2, 'Confirmation must allow navigation once');
  guard(true, { allowNavigationRef: { current: true } });
  answer = false;
  navigator.replace('/assistant/chamdiem/yeucau');
  assert.equal(calls.length, 3, 'Successful save/submit must not trap navigation');
  cleanup();
  assert.equal(navigator.push, originalPush); assert.equal(navigator.replace, originalReplace); assert.equal(unload, null);
  // StrictMode cleanup and replay must not leave nested guards behind.
  cleanup = effect();
  cleanup();
  assert.equal(navigator.push, originalPush); assert.equal(navigator.replace, originalReplace);
  console.log('PASS: BrowserRouter-compatible unsaved guard allows clean/saved navigation, blocks canceled dirty navigation, warns on unload and restores navigation on cleanup/replay.');
} finally {
  await server.close(); delete globalThis.__TA_NAV_HOOKS__;
  if (previousWindow === undefined) delete globalThis.window;
  else globalThis.window = previousWindow;
}
