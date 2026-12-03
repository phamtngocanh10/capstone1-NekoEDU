import apiClient from './client'

export const getForeignTeaching = () => apiClient.get('/manager/foreign-teaching').then(({ data }) => data)
export const createForeignTeachingPlan = (body) => apiClient.post('/manager/foreign-teaching/plans', body).then(({ data }) => data)
export const updateForeignTeachingRule = (planId, ruleId, body) => apiClient.put(`/manager/foreign-teaching/plans/${planId}/rules/${ruleId}`, body).then(({ data }) => data)
export const activateForeignTeachingPlan = (planId, body) => apiClient.post(`/manager/foreign-teaching/plans/${planId}/activate`, body).then(({ data }) => data)
