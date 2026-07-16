import { requestLogin, requestRegister, requestUserInfo, requestCheckUserId } from "../common/api/accountAPI";
import { axios } from "../common/lib/axios";

const savedToken = localStorage.getItem('accessToken');

const state = {
  token: savedToken,
  user: null,
  loading: false
};

const getters = {
  getToken: state => state.token,
  getUser: state => state.user,
  isAuthenticated: state => !!state.token && !!state.user,
  isLoading: state => state.loading
};

const mutations = {
  setToken: (state, token) => {
    state.token = token;
    if (token) {
      localStorage.setItem('accessToken', token);
      axios.defaults.headers.Authorization = 'Bearer ' + token;
    } else {
      localStorage.removeItem('accessToken');
      delete axios.defaults.headers.Authorization;
    }
  },
  setUser: (state, user) => {
    state.user = user;
  },
  setLoading: (state, loading) => {
    state.loading = loading;
  }
};

const actions = {
  initAuth: async ({ state, commit, dispatch }) => {
    if (!state.token) return;
    try {
      axios.defaults.headers.Authorization = 'Bearer ' + state.token;
      await dispatch('fetchUserInfo');
    } catch (error) {
      commit('setToken', null);
      commit('setUser', null);
    }
  },
  fetchUserInfo: async ({ commit }) => {
    const response = await requestUserInfo();
    commit('setUser', response.data);
    return response.data;
  },
  loginAction: async ({ commit, dispatch }, loginData) => {
    commit('setLoading', true);
    try {
      const response = await requestLogin(loginData);
      const accessToken = response.data.accessToken;
      commit('setToken', accessToken);
      await dispatch('fetchUserInfo');
      return response;
    } finally {
      commit('setLoading', false);
    }
  },
  registerAction: async ({ commit }, registerData) => {
    commit('setLoading', true);
    try {
      return await requestRegister(registerData);
    } finally {
      commit('setLoading', false);
    }
  },
  checkUserIdAction: async (_, userId) => {
    return requestCheckUserId(userId);
  },
  logoutAction: ({ commit }) => {
    commit('setToken', null);
    commit('setUser', null);
  }
};

export default {
  namespaced: true,
  state,
  getters,
  mutations,
  actions
};
