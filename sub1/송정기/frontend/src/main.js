import { createApp, h } from 'vue'
import ElementPlus from 'element-plus'
import store from './store'
import App from './App.vue'
import { VueAxios, axios } from './common/lib/axios'
import router from './common/lib/vue-router'

import 'element-plus/dist/index.css'

// Authorization 헤더는 common/lib/axios.js 요청 인터셉터가 매 요청마다 주입한다.
const app = createApp({
  render: () => h(App)
})
app.use(VueAxios, axios)
app.use(store)
app.use(router)
app.use(ElementPlus)

store.dispatch('accountStore/initAuth')

app.mount('#app')
