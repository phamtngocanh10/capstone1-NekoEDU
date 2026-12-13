import apiClient from './client'

export const getCourses = () => apiClient.get('/manager/courses').then((response) => response.data)
export const getClasses = (params) => apiClient.get('/manager/classes', { params }).then((response) => response.data)
export const getClass = (id) => apiClient.get(`/manager/classes/${id}`).then((response) => response.data)
export const createClass = (body) => apiClient.post('/manager/classes', body).then((response) => response.data)
export const deactivateClass = (id) => apiClient.delete(`/manager/classes/${id}`).then((response) => response.data)
export const deleteClass = (id) => apiClient.delete(`/manager/classes/${id}/permanent`)
export const getCatalog = () => apiClient.get('/manager/catalog').then((response) => response.data)
export const createCatalogCourse = (body) => apiClient.post('/manager/catalog/courses', body).then((response) => response.data)
export const updateCatalogCourse = (id, body) => apiClient.put(`/manager/catalog/courses/${id}`, body).then((response) => response.data)
