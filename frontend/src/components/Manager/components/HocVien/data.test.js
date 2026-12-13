import assert from 'node:assert/strict'
import test from 'node:test'
import { toFormValues } from './data.js'

test('editing an imported student omits hidden null guardian identity fields', () => {
  const student = {
    name: 'Học viên', birth: '10/03/2021', gender: 'Nam', address: '',
    parentPhone: '0900000000', parentName: null, parentRelationship: null,
    email: '', course: '1', className: 'Kindy A', fee: '', note: '',
  }
  const payload = JSON.parse(JSON.stringify({ ...toFormValues(student), fullName: 'Tên mới' }))
  assert.equal(Object.hasOwn(payload, 'parentName'), false)
  assert.equal(Object.hasOwn(payload, 'parentRelationship'), false)
  assert.deepEqual(payload, {
    fullName: 'Tên mới', birth: student.birth, gender: 'Nam', address: '',
    parentPhone: student.parentPhone, email: '', course: '1', className: 'Kindy A',
    fee: '', password: '', note: '',
  })
  assert.equal(student.parentName, null)
})

test('editing keeps guardian identity out even when it is known', () => {
  const payload = toFormValues({ parentName: 'Phụ huynh', parentRelationship: 'MOTHER' })
  assert.equal(Object.hasOwn(payload, 'parentName'), false)
  assert.equal(Object.hasOwn(payload, 'parentRelationship'), false)
})
