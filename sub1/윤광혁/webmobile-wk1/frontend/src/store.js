import { createStore } from 'vuex'
import { authApi } from './api'

export default createStore({
  state: { token: localStorage.getItem('accessToken'), user: null },
  getters: { authenticated: state => Boolean(state.token && state.user) },
  mutations: {
    setToken(state, token) { state.token = token; token ? localStorage.setItem('accessToken', token) : localStorage.removeItem('accessToken') },
    setUser(state, user) { state.user = user }
  },
  actions: {
    async initialize({ state, commit }) { if (!state.token) return; try { commit('setUser', (await authApi.me()).data) } catch { commit('setToken', null) } },
    async login({ commit }, form) { const { data } = await authApi.login(form); commit('setToken', data.accessToken); commit('setUser', (await authApi.me()).data) },
    logout({ commit }) { commit('setToken', null); commit('setUser', null) }
  }
})
