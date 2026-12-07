import apiClient from './client'

// Viewing a forecast never publishes it or modifies operational records.
export const getOperationalForecast = (signal) => apiClient
  .get('/manager/ai/preview', { signal })
  .then(({ data }) => data)

export const calculateEightSessionTuition = (payload) => apiClient
  .post('/manager/ai/tuition/calculate', payload)
  .then(({ data }) => data)

export const simulateTuitionWhatIf = (payload) => apiClient
  .post('/manager/ai/tuition/what-if', payload)
  .then(({ data }) => data)

export const getFinancialAiOverview = (horizon = 3, signal) => apiClient
  .get('/manager/ai/financial', { params: { horizon }, signal })
  .then(({ data }) => data)

export const reviewFinancialWarning = (payload) => apiClient
  .post('/manager/ai/financial-warnings/review', payload)
  .then(({ data }) => data)

export const getAiGovernance = (signal) => apiClient
  .get('/manager/ai/governance', { signal })
  .then(({ data }) => data)

export const reconcileAiActuals = (payload = {}) => apiClient
  .post('/manager/ai/reconcile-actuals', payload)
  .then(({ data }) => data)

export const getStudentAiEvaluation = (studentId, signal) => apiClient
  .get(`/manager/ai/students/${encodeURIComponent(studentId)}/evaluation`, { signal })
  .then(({ data }) => data)
