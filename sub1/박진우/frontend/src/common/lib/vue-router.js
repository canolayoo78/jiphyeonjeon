import { createRouter, createWebHistory } from 'vue-router'
import Home from '@/views/home/home'
import ConferencesDetail from '@/views/conferences/conference-detail'
import History from '@/views/history/history'
import fullMenu from '@/views/main/menu.json'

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
  return routes
}

const router = createRouter({
  history: createWebHistory(),
  routes: makeRoutesFromMenu()
})

router.beforeEach((to, from, next) => {
  if (to.meta.requiresAuth && !localStorage.getItem('accessToken')) {
    next({ name: 'home' })
    return
  }
  next()
})

export default router
