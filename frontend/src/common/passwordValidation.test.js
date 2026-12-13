import test from 'node:test'
import assert from 'node:assert/strict'
import { passwordError, passwordStrength } from './passwordValidation.js'

test('password feedback covers required, short, reused and mismatched inputs', () => {
  assert.match(passwordError('', 'NewPass@2026', 'NewPass@2026'), /hiện tại/)
  assert.match(passwordError('OldPass@2026', 'aB1!', 'aB1!'), /8 ký tự/)
  assert.match(passwordError('OldPass@2026', 'OldPass@2026', 'OldPass@2026'), /phải khác/)
  assert.match(passwordError('OldPass@2026', 'NewPass@2026', 'Different'), /chưa khớp/)
  assert.equal(passwordError('OldPass@2026', 'NewPass@2026', 'NewPass@2026'), '')
})

test('UTF-8 password length follows the backend 72-byte limit', () => {
  assert.equal(passwordError('OldPass@2026', 'ệ'.repeat(24), 'ệ'.repeat(24)), '')
  assert.match(passwordError('OldPass@2026', 'ệ'.repeat(25), 'ệ'.repeat(25)), /72 byte/)
})

test('a short password cannot be shown as strong', () => {
  assert.equal(passwordStrength('aB1!').label, 'Yếu')
  assert.equal(passwordStrength('NewStrong@2026').label, 'Mạnh')
  assert.equal(passwordStrength('').score, 0)
})
