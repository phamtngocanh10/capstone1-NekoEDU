import apiClient from './client'

// Viewing a forecast never publishes it or modifies operational records.
export const getOperationalForecast = (signal) => apiClient
  .get('/manager/ai/preview', { signal })
  .then(({ data }) => data)
