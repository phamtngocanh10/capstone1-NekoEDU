export function formatSnapshotDate(value) {
  return /^\d{4}-\d{2}-\d{2}$/.test(value ?? '') ? value.split('-').reverse().join('/') : value
}

// Import provenance belongs to internal audit/reporting, not customer pages.
export default function DataSourceNotice() {
  return null
}
