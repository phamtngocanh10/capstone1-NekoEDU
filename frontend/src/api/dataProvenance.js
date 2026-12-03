// Reject records explicitly identified as demonstration data at the API boundary.
// Records without a source keep the API's existing contract; the backend owns
// verification and import of the user's workbook.
const PRELOADED_SOURCE = /(?:^|[\s_:/-])(seed|demo|mock|sample|synthetic|simulated)(?:$|[\s_:/-])/i

export function isOperationalRecord(record) {
  if (!record || typeof record !== 'object') return false
  if (record.is_seed === true || record.is_demo === true || record.is_mock === true) return false
  return ![record.source, record.data_source, record.provenance?.source]
    .some((source) => typeof source === 'string' && PRELOADED_SOURCE.test(source.trim()))
}

export function normalizeAdmissionsData(result, empty) {
  const payload = result && typeof result === 'object' ? result : {}
  const normalized = { ...empty, ...payload }
  for (const [key, defaultValue] of Object.entries(empty)) {
    if (Array.isArray(defaultValue)) {
      normalized[key] = Array.isArray(payload[key]) ? payload[key].filter(isOperationalRecord) : []
    }
  }
  normalized.summary = payload.summary && typeof payload.summary === 'object' ? payload.summary : {}
  return normalized
}
