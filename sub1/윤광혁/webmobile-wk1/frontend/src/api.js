import axios from 'axios'

export const api = axios.create({ baseURL: '/api/v1', headers: { 'Content-Type': 'application/json' } })
api.interceptors.request.use(config => {
  const token = localStorage.getItem('accessToken')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})
api.interceptors.response.use(response => response, error => {
  if (error.response?.status === 401) localStorage.removeItem('accessToken')
  return Promise.reject(error)
})

export const authApi = {
  login: payload => api.post('/auth/login', payload),
  register: payload => api.post('/users', payload),
  me: () => api.get('/users/me'),
  checkId: id => api.get(`/users/${encodeURIComponent(id)}`)
}
export const meetingApi = {
  list: params => api.get('/conferences', { params }),
  detail: id => api.get(`/conferences/${id}`),
  create: payload => api.post('/conferences', payload),
  join: id => api.post(`/conferences/${id}/participants`),
  leave: id => api.patch(`/conferences/${id}/leave`),
  end: id => api.patch(`/conferences/${id}/end`),
  history: () => api.get('/histories')
}
