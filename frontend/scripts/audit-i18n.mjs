import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { parseSync } from 'rolldown/experimental'

const root = fileURLToPath(new URL('../src/', import.meta.url))
const read = locale => fs.readFileSync(new URL(`../src/locales/${locale}.json`, import.meta.url), 'utf8')
const vi = JSON.parse(read('vi')), en = JSON.parse(read('en'))
const vietnamese = /[À-ỹ]/u
const needsTranslation = value => typeof value === 'string' && (vietnamese.test(value) || vi[value.trim()] === value.trim() && en[value.trim()] !== undefined && en[value.trim()] !== value.trim())
const errors = [], review = []
const placeholders = text => [...text.matchAll(/\{(\w+)\}/g)].map(m => m[1]).sort().join(',')
for (const key of new Set([...Object.keys(vi), ...Object.keys(en)])) {
  if (!(key in vi) || !(key in en)) errors.push(`Dictionary key mismatch: ${key}`)
  else if (placeholders(vi[key]) !== placeholders(en[key])) errors.push(`Interpolation mismatch: ${key}`)
  else if (vietnamese.test(en[key]) && en[key] === vi[key]) errors.push(`Untranslated English entry: ${key}`)
}
for (const locale of ['vi', 'en']) {
  const keys = [...read(locale).matchAll(/^  ("(?:[^"\\]|\\.)*"):/gm)].map(m => JSON.parse(m[1]))
  if (keys.length !== new Set(keys).size) errors.push(`Duplicate keys in ${locale}.json`)
}
const uiAttributes = new Set(['label', 'title', 'subtitle', 'sub', 'placeholder', 'hint', 'empty', 'description', 'aria-label', 'alt', 'confirmText', 'cancelText', 'submitLabel', 'confirmLabel'])
const localizers = new Set(['uiT', 't', 'text', 'translate', 'translateDisplay'])
const sourceKeys = new Set()
let fileCount = 0, callCount = 0
function visit(node, ancestors, source, file) {
  if (!node || typeof node !== 'object') return
  const parent = ancestors.at(-1)
  const at = () => `${file}:${source.slice(0, node.start).split('\n').length}`
  const translated = ancestors.some(a => a.type === 'CallExpression' && localizers.has(a.callee?.name))
  // Shared form/table controls translate metadata at render time; enum and
  // initial values stay unchanged to preserve the API contract.
  const attribute = ancestors.findLast(a => a.type === 'JSXAttribute')
  const delegated = attribute && ['headings', 'fields', 'initial'].includes(attribute.name?.name)
  if (node.type === 'JSXText' && needsTranslation(node.value)) errors.push(`Hardcoded JSX text ${at()}: ${node.value.trim()}`)
  if (node.type === 'JSXAttribute' && uiAttributes.has(node.name?.name) && node.value?.type === 'Literal' && needsTranslation(node.value.value)) errors.push(`Hardcoded ${node.name.name} ${at()}: ${node.value.value}`)
  if (node.type === 'CallExpression' && ['uiT', 't'].includes(node.callee?.name)) {
    callCount++
    const key = node.arguments[0]
    if (key?.type === 'Literal' && typeof key.value === 'string') {
      sourceKeys.add(key.value)
      if (!(key.value in vi) || !(key.value in en)) errors.push(`Missing translation key ${at()}: ${key.value}`)
    }
  }
  if (node.type === 'CallExpression' && node.callee?.name === 'uiT') {
    const hasBinding = ancestors.some(a => ['ArrowFunctionExpression', 'FunctionDeclaration', 'FunctionExpression'].includes(a.type) && (
      a.params.some(p => p.type === 'Identifier' && p.name === 'uiT') || source.slice(a.body.start, a.body.end).includes('t: uiT')
    ))
    if (!hasBinding) errors.push(`Unbound translator ${at()}`)
  }
  if ((node.type === 'Literal' && typeof node.value === 'string' && vietnamese.test(node.value)) || node.type === 'TemplateLiteral' && node.quasis.some(q => vietnamese.test(q.value.cooked ?? ''))) {
    const inRenderedExpression = ancestors.some(a => a.type === 'JSXExpressionContainer')
    const eventHandler = ancestors.some(a => a.type === 'JSXAttribute' && (/^on[A-Z]/.test(a.name?.name) || ['value', 'defaultValue', 'options', 'items', 'columns', 'rows'].includes(a.name?.name)))
    if (inRenderedExpression && !translated && !delegated && !eventHandler && !ancestors.some(a => a.type === 'CallExpression')) {
      // Comparisons are API enums, not display labels.
      if (!['BinaryExpression', 'ObjectProperty', 'Property'].includes(parent?.type)) errors.push(`Hardcoded rendered expression ${at()}: ${source.slice(node.start, node.end)}`)
    }
  }
  if (process.argv.includes('--review') && node.type === 'JSXExpressionContainer' && node.expression?.type === 'Identifier' && /^(title|description|desc|name|subtitle|message|fileError|trangThai|summary|text)$/.test(node.expression.name)) review.push(`${at()}: ${node.expression.name}`)
  for (const [key, value] of Object.entries(node)) {
    if (['comments', 'loc'].includes(key)) continue
    if (Array.isArray(value)) value.forEach(child => visit(child, [...ancestors, node], source, file))
    else if (value && typeof value === 'object') visit(value, [...ancestors, node], source, file)
  }
}
function scan(dir) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name)
    if (entry.isDirectory()) { if (!['locales', 'i18n'].includes(entry.name)) scan(full); continue }
    if (!/\.[jt]sx?$/.test(entry.name) || entry.name.includes('.test.')) continue
    const source = fs.readFileSync(full, 'utf8')
    const result = parseSync(full, source, { lang: entry.name.endsWith('tsx') ? 'tsx' : entry.name.endsWith('jsx') ? 'jsx' : entry.name.endsWith('ts') ? 'ts' : 'js' })
    if (result.errors.length) throw new Error(`Cannot parse ${full}`)
    fileCount++
    visit(result.program, [], source, path.relative(root, full).replaceAll('\\', '/'))
  }
}
scan(root)
console.log(`${fileCount} source files; ${callCount} translation calls; ${sourceKeys.size} literal keys; ${Object.keys(vi).length} dictionary entries.`)
for (const item of [...new Set(errors)]) console.error(item)
for (const item of review) console.log(`Review dynamic content ${item}`)
if (errors.length) process.exitCode = 1
else console.log('PASS: dictionary parity, interpolation, literal keys and rendered UI text. API values and user content are excluded.')
