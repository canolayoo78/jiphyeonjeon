import VueAxios from 'vue-axios'
import axios from 'axios'

const BASE_URL = '/api/v1'
const DEFAULT_ACCEPT_TYPE = 'application/json'

axios.defaults.baseURL = BASE_URL
axios.defaults.headers['Content-Type'] = DEFAULT_ACCEPT_TYPE

axios.interceptors.request.use(config => {
  const accessToken = localStorage.getItem('accessToken')
  if (accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`
  }
  return config
})

axios.interceptors.response.use(
  response => response,
  error => {
    const status = error.response?.status
    const message = error.response?.data?.message || error.response?.data?.error

    if (status === 401) {
      localStorage.removeItem('accessToken')
      if (message?.includes('Expired')) {
        window.alert('세션이 만료되었습니다.')
      } else if (message?.includes('JWT') || message?.includes('Signature')) {
        window.alert('세션이 유효하지 않습니다.')
      }
    }

    if (status === 403) {
      window.alert('접근 권한이 없습니다.')
    }

    return Promise.reject(error)
  }
)

export { VueAxios, axios }
export default { VueAxios, axios }
