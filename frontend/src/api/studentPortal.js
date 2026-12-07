import apiClient from './client'

const base = '/student-portal'
const idPath = (id) => encodeURIComponent(String(id))

export const studentPortalApi = {
  bootstrap: () => apiClient.get(`${base}/bootstrap`).then(({ data }) => data),
  register: (payload) => apiClient.post(`${base}/registrations`, payload).then(({ data }) => data),
  review: (payload) => apiClient.post(`${base}/reviews`, payload).then(({ data }) => data),
  leaveRequest: (payload) => apiClient.post(`${base}/leave-requests`, payload).then(({ data }) => data),
  feedback: (payload) => apiClient.post(`${base}/feedback`, payload).then(({ data }) => data),
  requestPayment: (id, payload) => apiClient.post(`${base}/invoices/${idPath(id)}/payment-requests`, payload).then(({ data }) => data),
  profile: (payload) => apiClient.put(`${base}/profile`, payload).then(({ data }) => data),
  readNotification: (id, isRead) => apiClient.patch(`${base}/notifications/${idPath(id)}/read`, { isRead }).then(({ data }) => data),
  readAllNotifications: () => apiClient.post(`${base}/notifications/read-all`).then(({ data }) => data),
  reply: (id, payload) => apiClient.post(`${base}/notifications/${idPath(id)}/replies`, payload).then(({ data }) => data),
}

export async function portalFileSource(file) {
  if (!/^\/student-portal\/(documents|notification-files)\/\d+\/download$/.test(file.downloadPath || '')
    && !/^\/student-portal\/payment-requests\/\d+\/proof\/download$/.test(file.downloadPath || '')) {
    throw new Error('Tệp chưa được chia sẻ hoặc đã bị gỡ.')
  }
  const { data } = await apiClient.get(file.downloadPath, { responseType: 'blob' })
  return URL.createObjectURL(data)
}

export async function paymentAccountQrSource(path) {
  if (path !== '/student-portal/payment-account/qr') throw new Error('Không tải được mã QR nhận học phí.')
  const { data } = await apiClient.get(path, { responseType: 'blob' })
  return URL.createObjectURL(data)
}

export async function downloadPortalFile(file) {
  const url = await portalFileSource(file)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = file.ten || 'tep-dinh-kem'
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
