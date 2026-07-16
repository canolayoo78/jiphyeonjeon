import { createRouter, createWebHistory } from 'vue-router'
import HomePage from './pages/HomePage.vue'
import MeetingPage from './pages/MeetingPage.vue'
import HistoryPage from './pages/HistoryPage.vue'

const router = createRouter({ history: createWebHistory(), routes: [
  { path: '/', name: 'home', component: HomePage },
  { path: '/conferences/:conferenceId', name: 'meeting', component: MeetingPage, meta: { auth: true } },
  { path: '/history', name: 'history', component: HistoryPage, meta: { auth: true } }
] })
router.beforeEach(to => to.meta.auth && !localStorage.getItem('accessToken') ? { name: 'home' } : true)
export default router
