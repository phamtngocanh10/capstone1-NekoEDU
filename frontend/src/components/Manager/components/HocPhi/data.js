export const STATUS = {
  overdue: { label: 'Quá hạn', tone: 'red' },
  soon: { label: 'Sắp đến hạn', tone: 'amber' },
  paid: { label: 'Đã thanh toán', tone: 'green' },
  pending: { label: 'Chờ đối soát', tone: 'amber' },
}
export const FILTERS = [
  { value: 'all', label: 'Tất cả' }, { value: 'overdue', label: 'Quá hạn' }, { value: 'soon', label: 'Sắp đến hạn' }, { value: 'paid', label: 'Đã thanh toán' }, { value: 'pending', label: 'Chờ đối soát' },
]

// Money received is already included in paid/balance, even while reconciliation
// is pending. Status alone must not make a fully funded invoice collectible.
export const collectableInvoices = (invoices) => invoices.filter((invoice) => Number(invoice.balance) > 0)
export const canCollectPayment = (invoice, amount) => Boolean(invoice)
  && Number.isFinite(amount) && amount > 0 && amount <= Number(invoice.balance)
export const hasPendingReconciliation = (invoice) => invoice.status === 'pending'
  || String(invoice.reconciliationStatus ?? '').toUpperCase() === 'PENDING'
