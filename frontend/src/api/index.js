import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 60000,
})

export const sourcesApi = {
  list: () => api.get('/sources/'),
  create: (data) => api.post('/sources/', data),
  get: (id) => api.get(`/sources/${id}`),
  delete: (id) => api.delete(`/sources/${id}`),
  tables: (id) => api.get(`/sources/${id}/tables`),
  scan: (id, data) => api.post(`/sources/${id}/scan`, data),
  scanResults: (id) => api.get(`/sources/${id}/scan-results`),
}

export const maskingApi = {
  createRule: (data) => api.post('/masking/rules', data),
  listRules: (sourceId) => api.get('/masking/rules', { params: { source_id: sourceId } }),
  deleteRule: (id) => api.delete(`/masking/rules/${id}`),
  preview: (sourceId, tableName, limit = 10) =>
    api.post(`/masking/preview?source_id=${sourceId}&table_name=${tableName}&limit=${limit}`),
  execute: (data) => api.post('/masking/execute', data),
}

export const privacyApi = {
  analyze: (data) => api.post('/privacy/analyze', data),
  applyKAnonymity: (data) => api.post('/privacy/apply-k-anonymity', data),
  listReports: () => api.get('/privacy/reports'),
  getReport: (id) => api.get(`/privacy/reports/${id}`),
}

export const syntheticApi = {
  generate: (data) => api.post('/synthetic/generate', data),
  profile: (sourceId, tableName) =>
    api.post(`/synthetic/profile?source_id=${sourceId}&table_name=${tableName}`),
  compare: (sourceId, origTable, synTable) =>
    api.post(`/synthetic/compare?source_id=${sourceId}&original_table=${origTable}&synthetic_table=${synTable}`),
  listTasks: (sourceId) => api.get('/synthetic/tasks', { params: { source_id: sourceId } }),
}

export default api
