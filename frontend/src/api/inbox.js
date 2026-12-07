import apiClient from './client'

const base = '/manager/student-portal'

export const getManagerInbox = () => apiClient.get(`${base}/inbox`).then(({ data }) => data)
export const reviewRegistration = (id, body) => apiClient.post(`${base}/registrations/${encodeURIComponent(id)}/review`, body).then(({ data }) => data)
export const reviewLeaveRequest = (id, body) => apiClient.post(`${base}/leave-requests/${encodeURIComponent(id)}/review`, body).then(({ data }) => data)
export const resolveFeedback = (id, body) => apiClient.post(`${base}/feedback/${encodeURIComponent(id)}/resolve`, body).then(({ data }) => data)
