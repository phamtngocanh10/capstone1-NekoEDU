import apiClient from './client'

const base = '/manager/student-portal'

export const getPaymentRequests = () => apiClient.get(`${base}/inbox`).then(({ data }) => ({
  items: (data.items ?? []).filter((item) => item.type === 'payment'),
}))

export const reviewPaymentRequest = (id, payload) => apiClient.post(
  `${base}/payment-requests/${encodeURIComponent(String(id))}/review`, payload,
).then(({ data }) => data)

export async function paymentProofSource(proof) {
  if (!/^\/manager\/student-portal\/payment-requests\/\d+\/proof\/download$/.test(proof?.downloadPath ?? '')) {
    throw new Error('Ảnh chuyển khoản chưa được chia sẻ.')
  }
  const { data } = await apiClient.get(proof.downloadPath, { responseType: 'blob' })
  if (!['image/png', 'image/jpeg', 'image/webp'].includes(data.type)) {
    throw new Error('Không đọc được ảnh chuyển khoản.')
  }
  return URL.createObjectURL(data)
}
