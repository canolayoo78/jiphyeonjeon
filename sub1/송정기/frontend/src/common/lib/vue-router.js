import { createRouter, createWebHistory } from 'vue-router'
import Home from '@/views/home/home'
import ConferencesDetail from '@/views/conferences/conference-detail'
import History from '@/views/history/history'
import fullMenu from '@/views/main/menu.json'
import store from '@/store'

function makeRoutesFromMenu () {
  let routes = Object.keys(fullMenu).map((key) => {
    if (key === 'home') {
      return { path: fullMenu[key].path, name: key, component: Home }
    } else if (key === 'history') {
      return { path: fullMenu[key].path, name: key, component: History, meta: { requiresAuth: true } }
    }
    return null
  })

  routes = routes.filter(item => item)
  routes.push({
    path: '/conferences/:conferenceId',
    name: 'conference-detail',
    component: ConferencesDetail,
    meta: { requiresAuth: true }
  })
  routes.push({
    path: '/:pathMatch(.*)*',
    redirect: { name: 'home' }
  })
  return routes
}

const router = createRouter({
  history: createWebHistory(),
  routes: makeRoutesFromMenu()
})

router.beforeEach((to, from, next) => {
  // 가드는 store getter와 동일한 토큰 소스를 사용해 판정한다(localStorage 직접 참조 제거).
  // 초기 진입 시 initAuth의 GET /users/me 응답 전에도 통과해야 하므로 token 유무만 확인한다.
  if (to.meta.requiresAuth && !store.getters['accountStore/getToken']) {
    next({ name: 'home' })
    return
  }
  next()
})

export default router
