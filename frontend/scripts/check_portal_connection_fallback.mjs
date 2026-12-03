// Exercise the actual response interceptor without a browser, credentials or network requests.
import assert from 'node:assert/strict'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

const values = new Map()
const previousStorage = globalThis.localStorage
const previousWindow = globalThis.window
globalThis.localStorage = {
  getItem: (key) => values.get(key) ?? null,
  removeItem: (key) => values.delete(key),
}
globalThis.window = { location: { pathname: '/student/trangchu', href: '' } }
const server = await createServer({ server: { middlewareMode: true, ws: false }, appType: 'custom' })
try {
  const { default: apiClient } = await server.ssrLoadModule('/src/api/client.js')
  assert.equal(apiClient.defaults.timeout, 15000, 'Do not hide a slow backend by increasing the timeout')
  async function rejectWith(error, expected) {
    apiClient.defaults.adapter = async () => { throw error }
    await assert.rejects(apiClient.get('/test-only'), (failure) => {
      assert.equal(failure, error)
      assert.equal(failure.message, expected)
      return true
    })
  }
  for (const code of ['ECONNABORTED', 'ETIMEDOUT']) {
    await rejectWith({ code, message: 'timeout' }, 'Máy chủ phản hồi chậm. Vui lòng thử lại.')
  }
  await rejectWith({ code: 'ERR_NETWORK', message: 'Network Error' }, 'Không thể kết nối với hệ thống. Vui lòng thử lại.')
  await rejectWith({ code: 'ERR_CANCELED', message: 'Canceled by caller' }, 'Canceled by caller')
  await rejectWith({ __CANCEL__: true, message: 'Canceled by Axios' }, 'Canceled by Axios')
  await rejectWith({ response: { status: 503, data: { message: 'Hệ thống đang bảo trì.' } } }, 'Hệ thống đang bảo trì.')
  await rejectWith({ response: { status: 422, data: { message: 'Invalid', errors: {
    amount: ['Số tiền không hợp lệ.'], recipientCoverage: { missing: 3 },
  } } } }, 'Số tiền không hợp lệ.')
  values.set('access_token', 'test-value')
  values.set('neko-auth-user', 'test-value')
  await rejectWith({ response: { status: 401, data: { message: 'Phiên đăng nhập đã hết hạn.' } } }, 'Phiên đăng nhập đã hết hạn.')
  assert.equal(values.size, 0)
  assert.equal(window.location.href, '/login')

  const { StudentParentProvider, StudentPortalStatus } = await server.ssrLoadModule('/src/components/StudentParent/layout/NguCanhHocVien.jsx')
  const initial = renderToStaticMarkup(React.createElement(StudentParentProvider, null, React.createElement('div', null, 'private child')))
  assert.ok(initial.includes('sp-access-card'))
  assert.ok(initial.includes('NEKO EDU'))
  assert.ok(initial.includes('Đang tải thông tin học viên'))
  assert.ok(initial.includes('role="status"'))
  assert.ok(initial.includes('aria-busy="true"'))
  assert.ok(initial.includes('disabled=""'))
  assert.ok(!initial.includes('private child'))
  assert.ok(!initial.includes('lc-pad'))
  for (const [title, description] of [
    ['Chưa tải được thông tin học viên', 'Máy chủ phản hồi chậm. Vui lòng thử lại.'],
    ['Chưa liên kết hồ sơ học viên', 'Vui lòng liên hệ trung tâm để liên kết hồ sơ với tài khoản của bạn.'],
  ]) {
    const html = renderToStaticMarkup(React.createElement(StudentPortalStatus, { title, description, onRetry() {} }))
    assert.ok(html.includes(title) && html.includes(description))
    assert.ok(html.includes('role="alert"'))
    assert.ok(html.includes('href="/login"'))
    assert.ok(html.includes('u-btn u-btn--primary'))
    assert.ok(!html.includes('disabled=""'))
    assert.ok(!/Backend|8000|lc-pad/.test(html))
  }
  console.log('PASS: timeout/network/cancellation/API validation/expired session classification; styled initial loading/error/unlinked states with pending retry disabled.')
} finally {
  await server.close()
  if (previousStorage === undefined) delete globalThis.localStorage
  else globalThis.localStorage = previousStorage
  if (previousWindow === undefined) delete globalThis.window
  else globalThis.window = previousWindow
}
