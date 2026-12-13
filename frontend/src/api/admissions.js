import apiClient from './client'

export const getAdmissionForecast = (scope) => apiClient.get(`/manager/admissions/forecast/${scope}`, { timeout: 45000 }).then((response) => response.data)
export const getRetention = () => apiClient.get('/manager/admissions/retention').then((response) => response.data)
export const getDropout = () => apiClient.get('/manager/admissions/dropout').then((response) => response.data)
export const reviewProposal = (id, decision, note = '') => apiClient.post(`/manager/ai-alerts/${id}/review`, { decision, note }).then((response) => response.data)

export const getAdmissionLeads = (params = {}) => apiClient.get('/admission-leads', { params }).then((response) => response.data)
export const createAdmissionLead = (body) => apiClient.post('/admission-leads', body).then((response) => response.data)
export const updateAdmissionLead = (id, body) => apiClient.patch(`/admission-leads/${id}`, body).then((response) => response.data)
export const convertAdmissionLead = (id, body) => apiClient.post(`/admission-leads/${id}/convert`, body).then((response) => response.data)
export const getLevels = () => apiClient.get('/levels').then((response) => response.data)
