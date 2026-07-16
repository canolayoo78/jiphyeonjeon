import { createApp, h } from 'vue'
import ElementPlus from 'element-plus'
import store from './store'
import App from './App.vue'
import { VueAxios, axios } from './common/lib/axios'
import router from './common/lib/vue-router'

import 'element-plus/dist/index.css'

const accessToken = localStorage.getItem('accessToken')
if (accessToken) {
  axios.defaults.headers.Authorization = 'Bearer ' + accessToken
}

const app = createApp({
  render: () => h(App)
})
app.use(VueAxios, axios)
app.use(store)
app.use(router)
app.use(ElementPlus)

store.dispatch('accountStore/initAuth')

app.mount('#app')
