// Run the real provider with controlled hooks and API promises; replay mount cleanup/setup
// as React StrictMode does, without a browser, network, storage or business mutations.
import assert from 'node:assert/strict'
import { createServer } from 'vite'

const slots = []
let cursor = 0
let effect
const hooks = {
  useState(initial) {
    const index = cursor++
    if (!(index in slots)) slots[index] = typeof initial === 'function' ? initial() : initial
    return [slots[index], (value) => { slots[index] = typeof value === 'function' ? value(slots[index]) : value }]
  },
  useRef(initial) {
    const index = cursor++
    return slots[index] ??= { current: initial }
  },
  useCallback(callback, dependencies) {
    const index = cursor++
    const previous = slots[index]
    if (!previous || dependencies.some((value, i) => !Object.is(value, previous.dependencies[i]))) {
      slots[index] = { callback, dependencies }
    }
    return slots[index].callback
  },
  useEffect(callback) { cursor++; effect = callback },
}
const requests = []
let registrationCalls = 0
const fakeApi = {
  bootstrap() {
    let resolve, reject
    const promise = new Promise((yes, no) => { resolve = yes; reject = no })
    requests.push({ promise, resolve, reject })
    return promise
  },
  async register() { registrationCalls++; return { saved: true } },
}
globalThis.__PORTAL_LIFECYCLE_HOOKS__ = hooks
globalThis.__PORTAL_LIFECYCLE_API__ = fakeApi
const virtualHooks = '\0portal-lifecycle-hooks'
const server = await createServer({ server: { middlewareMode: true, ws: false }, appType: 'custom', plugins: [{
  name: 'portal-lifecycle-controlled-hooks', enforce: 'pre',
  resolveId(id) { if (id === 'portal-lifecycle-hooks') return virtualHooks },
  load(id) {
    if (id === virtualHooks) return `
      export { createContext, useContext } from 'react';
      const hooks = globalThis.__PORTAL_LIFECYCLE_HOOKS__;
      export const { useState, useRef, useCallback, useEffect } = hooks;`
    if (id.replaceAll('\\', '/').endsWith('/src/api/studentPortal.js')) {
      return 'export const studentPortalApi = globalThis.__PORTAL_LIFECYCLE_API__;'
    }
  },
  transform(code, id) {
    if (id.replaceAll('\\', '/').endsWith('/StudentParent/layout/NguCanhHocVien.jsx')) {
      return code.replace("from 'react';", "from 'portal-lifecycle-hooks';")
    }
  },
}] })
const result = (revision) => ({ revision, hocVien: [{ ma: 'test-student' }], khoaHoc: [], ghiDanh: [], hoaDon: [], thongBao: [] })
const flush = async () => { await Promise.resolve(); await Promise.resolve(); await Promise.resolve() }
try {
  const { StudentParentProvider } = await server.ssrLoadModule('/src/components/StudentParent/layout/NguCanhHocVien.jsx')
  const render = () => { cursor = 0; return StudentParentProvider({ children: null }).props.value }
  render()
  const cleanup = effect()
  cleanup()
  const cleanupReplay = effect()
  assert.equal(requests.length, 1, 'StrictMode mount replay must share only its initial bootstrap request')
  requests[0].resolve(result('initial'))
  await flush()
  let context = render()
  assert.equal(context.data.revision, 'initial', 'Replayed effect must settle despite the first effect cleanup')
  assert.equal(context.loading, false)

  const refresh = context.refreshData()
  assert.equal(requests.length, 2, 'Manual refresh must issue a fresh request')
  requests[1].resolve(result('manual'))
  await refresh
  context = render()
  assert.equal(context.data.revision, 'manual')

  const oldRead = context.refreshData()
  const mutation = context.registerCourse({})
  await flush()
  assert.equal(registrationCalls, 1)
  assert.equal(requests.length, 4, 'Post-mutation refresh must not reuse an already pending read')
  requests[3].resolve(result('after-mutation'))
  assert.deepEqual(await mutation, { saved: true })
  requests[2].resolve(result('stale-before-mutation'))
  await oldRead
  context = render()
  assert.equal(context.data.revision, 'after-mutation', 'An older response must not overwrite committed data')
  assert.equal(context.loading, false)
  assert.equal(context.error, '')

  const unmountedRead = context.refreshData()
  cleanupReplay()
  requests[4].resolve(result('after-unmount'))
  await unmountedRead
  assert.equal(render().data.revision, 'after-mutation', 'An unmounted provider must not apply a late response')
  console.log('PASS: StrictMode initial replay makes one GET and settles; manual and post-mutation refreshes stay fresh; stale/unmounted responses remain ignored.')
} finally {
  await server.close()
  delete globalThis.__PORTAL_LIFECYCLE_HOOKS__
  delete globalThis.__PORTAL_LIFECYCLE_API__
}
