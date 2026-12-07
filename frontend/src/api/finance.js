import apiClient from './client'
import { isOperationalRecord } from './dataProvenance'

export const getTuition = (params) => apiClient.get('/manager/tuition', { params }).then((response) => response.data)
export const getTuitionPolicyDraft = (signal) => apiClient.get('/tuition-policies/draft', { signal }).then(({ data }) => data)
export const getTuitionRisks = () => apiClient.get('/manager/tuition/risks').then(({ data }) => ({
  ...data, items: Array.isArray(data.items) ? data.items.filter(isOperationalRecord) : [],
}))
export const remindTuitionRisk = (id) => apiClient.post(`/manager/tuition/risks/${id}/remind`).then((response) => response.data)
export const getPayments = (studentId) => apiClient.get(`/manager/students/${studentId}/payments`).then((response) => response.data)
export const collectPayment = (body) => apiClient.post('/manager/payments', body).then((response) => response.data)
export const getLedger = (params) => apiClient.get('/manager/ledger', { params }).then((response) => response.data)
export const addLedgerEntry = (body) => apiClient.post('/manager/ledger', body).then((response) => response.data)
export const getExecutiveReport = (params) => apiClient.get('/manager/reports/summary', { params }).then((response) => response.data)
export const getDiscounts = () => apiClient.get('/manager/discounts').then((response) => response.data)
export const createDiscount = (body) => apiClient.post('/manager/discounts', body).then((response) => response.data)
export const updateDiscount = (id, body) => apiClient.put(`/manager/discounts/${id}`, body).then((response) => response.data)
export const deactivateDiscount = (id) => apiClient.delete(`/manager/discounts/${id}`).then((response) => response.data)
export const closePayroll = (month) => apiClient.post(`/manager/payroll/${month}/close`).then((response) => response.data)
export const getPayroll = (month) => apiClient.get('/manager/payroll', { params: { month } }).then(({ data }) => data)
const staffPayrollUrl = (month, staffId) => `/manager/payroll/${month}/staff/${staffId}`
export const getStaffPayroll = (month, staffId) => apiClient.get(staffPayrollUrl(month, staffId)).then(({ data }) => data)
export const updateStaffPayroll = (month, staffId, body) => apiClient.put(staffPayrollUrl(month, staffId), body).then(({ data }) => data)
export const confirmStaffSession = (month, staffId, sessionId, body) => apiClient.put(`${staffPayrollUrl(month, staffId)}/sessions/${sessionId}`, body).then(({ data }) => data)
export const approveStaffPayroll = (month, staffId) => apiClient.post(`${staffPayrollUrl(month, staffId)}/approve`).then(({ data }) => data)
export const payStaffPayroll = (month, staffId, body) => apiClient.post(`${staffPayrollUrl(month, staffId)}/pay`, body).then(({ data }) => data)

export const operationError = (error) => error.response?.data?.message || error.message || 'Không thể kết nối máy chủ'
export function sqlDate(value) {
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value
  const parts = String(value).split('/')
  if (parts.length !== 3) throw new Error('Ngày phải có dạng dd/mm/yyyy')
  return `${parts[2]}-${parts[1].padStart(2, '0')}-${parts[0].padStart(2, '0')}`
}
export async function encodeFiles(files = []) {
  return Promise.all(files.filter(Boolean).map(async (file) => {
    if (!(file instanceof File)) throw new Error('Vui lòng chọn lại tệp chứng từ từ máy tính')
    if (file.size < 1 || file.size > 20 * 1024 * 1024) throw new Error('Tệp phải từ 1 byte đến 20 MB')
    const content = await new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result).split(',')[1])
      reader.onerror = () => reject(new Error('Không đọc được tệp'))
      reader.readAsDataURL(file)
    })
    return { name: file.name, mime: file.type || 'application/octet-stream', content }
  }))
}
