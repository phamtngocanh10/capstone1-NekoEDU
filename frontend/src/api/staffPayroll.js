import apiClient from './client';

export const getPersonalPayroll = month => apiClient.get('/staff/payroll', {
  params: { month },
}).then(response => response.data);
