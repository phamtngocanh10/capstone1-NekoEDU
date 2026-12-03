import apiClient from './client'

export const getRecipientAccounts = () => apiClient.get('/manager/recipient-accounts').then(({ data }) => data)
export const provisionRecipientAccounts = (studentIds) => apiClient.post('/manager/recipient-accounts/provision', {
  student_ids: studentIds, confirm: true,
}, { timeout: 120000 }).then(({ data }) => data)
