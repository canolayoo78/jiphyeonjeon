<template>
  <div class="main-header" :style="{ height }">
    <div class="logo-wrapper" @click="clickLogo">
      <div class="ic ic-logo"></div>
    </div>

    <div class="hide-on-small desktop-tools">
      <input
        v-model.trim="state.searchValue"
        type="text"
        class="header-search"
        placeholder="검색"
        @keydown.enter="submitSearch"
      />

      <div class="button-wrapper">
        <template v-if="state.isAuthenticated">
          <span class="user-label">{{ state.userName }}</span>
          <button class="btn-neutral" @click="clickLogout">로그아웃</button>
        </template>
        <template v-else>
          <button class="btn-neutral" @click="clickRegister">회원가입</button>
          <button class="btn-primary" @click="clickLogin">로그인</button>
        </template>
      </div>
    </div>

    <div class="hide-on-big mobile-tools">
      <button class="menu-icon-wrapper" type="button" @click="changeCollapse">☰</button>
      <div class="mobile-sidebar-wrapper" v-if="!state.isCollapse">
        <div class="mobile-sidebar">
          <div class="mobile-sidebar-tool-wrapper">
            <div class="logo-wrapper"><div class="ic ic-logo"></div></div>
            <input
              v-model.trim="state.searchValue"
              type="text"
              class="mobile-search-input"
              placeholder="검색"
              @keydown.enter="submitSearch"
            />
            <template v-if="state.isAuthenticated">
              <div class="mobile-user-label">{{ state.userName }}</div>
              <button class="mobile-sidebar-btn" @click="clickLogout">로그아웃</button>
            </template>
            <template v-else>
              <button class="mobile-sidebar-btn register-btn" @click="clickRegister">회원가입</button>
              <button class="mobile-sidebar-btn login-btn" @click="clickLogin">로그인</button>
            </template>
          </div>

          <ul class="menu">
            <li
              v-for="item in state.menuItems"
              :key="item.key"
              :class="{ active: item.key === state.activeMenu }"
              @click="menuSelect(item)"
            >
              <span>{{ item.title }}</span>
            </li>
          </ul>
        </div>
        <div class="mobile-sidebar-backdrop" @click="changeCollapse"></div>
      </div>
    </div>
  </div>
</template>

<script>
import { computed, reactive } from 'vue'
import { useStore } from 'vuex'
import { useRouter } from 'vue-router'

export default {
  name: 'MainHeader',

  props: {
    height: {
      type: String,
      default: '70px'
    }
  },

  setup(props, { emit }) {
    const store = useStore()
    const router = useRouter()

    const state = reactive({
      searchValue: '',
      isCollapse: true,
      isAuthenticated: computed(() => store.getters['accountStore/isAuthenticated']),
      userName: computed(() => {
        const user = store.getters['accountStore/getUser']
        return user ? user.name : ''
      }),
      activeMenu: computed(() => store.getters['menuStore/getActiveMenu']),
      menuItems: computed(() => {
        const menus = store.getters['menuStore/getMenus']
        const isAuthenticated = store.getters['accountStore/isAuthenticated']
        return Object.keys(menus)
          .filter(key => key === 'home' || isAuthenticated)
          .map(key => ({
            key,
            title: menus[key].name
          }))
      })
    })

    const menuSelect = item => {
      store.commit('menuStore/setMenuActiveMenuName', item.key)
      router.push({ name: item.key })
      state.isCollapse = true
    }

    const clickLogo = () => {
      store.commit('menuStore/setMenuActiveMenuName', 'home')
      router.push({ name: 'home' })
    }

    const clickLogin = () => {
      emit('openLoginDialog')
      state.isCollapse = true
    }

    const clickRegister = () => {
      emit('openRegisterDialog')
      state.isCollapse = true
    }

    const clickLogout = async () => {
      await store.dispatch('accountStore/logoutAction')
      store.commit('menuStore/setMenuActiveMenuName', 'home')
      router.push({ name: 'home' })
      state.isCollapse = true
    }

    const submitSearch = () => {
      emit('searchConferences', state.searchValue)
      state.isCollapse = true
    }

    const changeCollapse = () => {
      state.isCollapse = !state.isCollapse
    }

    return {
      state,
      menuSelect,
      clickLogo,
      clickLogin,
      clickRegister,
      clickLogout,
      submitSearch,
      changeCollapse
    }
  }
}
</script>

<style scoped>
.main-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 10px 20px;
  width: 100%;
  min-width: 0;
}

.logo-wrapper {
  cursor: pointer;
}

.logo-wrapper .ic.ic-logo {
  width: 70px;
  height: 50px;
  background-image: url('../../../assets/images/ssafy-logo.png');
  background-repeat: no-repeat;
  background-size: contain;
}

.desktop-tools {
  display: none;
  min-width: 0;
}

.header-search,
.mobile-search-input {
  height: 38px;
  padding: 0 12px;
  border: 1px solid #d1d5db;
  border-radius: 4px;
  background: white;
}

.header-search {
  width: min(100%, 560px);
  min-width: 0;
}

.button-wrapper {
  display: flex;
  align-items: center;
  gap: 10px;
}

.btn-neutral,
.btn-primary,
.mobile-sidebar-btn {
  height: 38px;
  border: none;
  border-radius: 4px;
  cursor: pointer;
}

.btn-neutral,
.btn-primary {
  padding: 0 18px;
}

.btn-neutral {
  background: #f3f4f6;
}

.btn-primary {
  background: #409eff;
  color: white;
}

.user-label,
.mobile-user-label {
  color: #374151;
  font-size: 14px;
}

.mobile-tools {
  display: block;
}

.menu-icon-wrapper {
  width: 38px;
  height: 38px;
  border: none;
  background: transparent;
  font-size: 24px;
  cursor: pointer;
}

.mobile-sidebar-wrapper {
  position: fixed;
  inset: 0;
  z-index: 100;
}

.mobile-sidebar {
  width: 260px;
  height: 100vh;
  background: white;
  padding: 20px 14px;
}

.mobile-sidebar-tool-wrapper {
  display: grid;
  gap: 10px;
}

.mobile-sidebar-btn {
  background: #f3f4f6;
}

.mobile-sidebar-btn.login-btn {
  background: #409eff;
  color: white;
}

.mobile-sidebar-backdrop {
  position: absolute;
  inset: 0 0 0 260px;
  background: rgba(0, 0, 0, 0.35);
}

.menu {
  list-style: none;
  margin: 20px 0 0;
  padding: 0;
}

.menu li {
  padding: 12px 10px;
  cursor: pointer;
}

.menu li.active {
  color: #409eff;
  font-weight: 700;
}

@media (min-width: 768px) {
  .desktop-tools {
    display: grid;
    width: 100%;
    grid-template-columns: 1fr auto;
    align-items: center;
    gap: 24px;
  }

  .header-search {
    justify-self: center;
  }

  .mobile-tools {
    display: none;
  }
}
</style>
