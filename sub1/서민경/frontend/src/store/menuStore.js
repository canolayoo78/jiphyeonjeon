import menuData from "../views/main/menu.json";

const state = {
  activeMenu: "home",
  menus: menuData
};

const getters = {
  getMenus: state => state.menus,
  getActiveMenu: state => state.activeMenu,
  getActiveMenuIndex: state => {
    const keys = Object.keys(state.menus);
    return keys.findIndex(item => item === state.activeMenu);
  }
};

const mutations = {
  setMenuActive: (state, index) => {
    const keys = Object.keys(state.menus);
    state.activeMenu = keys[index] || 'home';
  },
  setMenuActiveMenuName: (state, menuName) => {
    state.activeMenu = menuName;
  }
};

export default {
  namespaced: true,
  state,
  getters,
  mutations
};
