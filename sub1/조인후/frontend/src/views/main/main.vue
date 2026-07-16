<template>
  <div class="main-wrapper">
    <main-header
      :height="'70px'"
      @openLoginDialog="onOpenLoginDialog"
      @openRegisterDialog="onOpenRegisterDialog"
      @searchConferences="onSearchConferences"/>
    <div class="main-container">
      <aside class="sidebar hide-on-small" style="width: 240px;">
        <main-sidebar :width="'240px'"/>
      </aside>
      <main class="main-content">
        <router-view></router-view>
      </main>
    </div>
    <main-footer :height="'110px'"/>
    <login-dialog
      :open="loginDialogOpen"
      @closeLoginDialog="onCloseLoginDialog"/>
    <register-dialog
      :open="registerDialogOpen"
      @closeRegisterDialog="onCloseRegisterDialog"/>
  </div>
</template>

<script>
import { mapActions } from 'vuex'
import LoginDialog from './components/login-dialog'
import RegisterDialog from './components/register-dialog'
import MainHeader from './components/main-header'
import MainSidebar from './components/main-sidebar'
import MainFooter from './components/main-footer'

export default {
  name: 'Main',
  components: {
    MainHeader,
    MainSidebar,
    MainFooter,
    LoginDialog,
    RegisterDialog
  },
  data() {
    return {
      loginDialogOpen: false,
      registerDialogOpen: false
    }
  },
  mounted() {
    this.initAuth()
  },
  methods: {
    ...mapActions('accountStore', ['initAuth']),
    onOpenLoginDialog() {
      this.loginDialogOpen = true
    },
    onCloseLoginDialog() {
      this.loginDialogOpen = false
    },
    onOpenRegisterDialog() {
      this.registerDialogOpen = true
    },
    onCloseRegisterDialog() {
      this.registerDialogOpen = false
    },
    onSearchConferences(keyword) {
      this.$router.push({
        name: 'home',
        query: {
          ...(keyword ? { q: keyword } : {})
        }
      })
    }
  }
}
</script>

<style>
@import './main.css';
@import '../../common/css/common.css';

.main-wrapper {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
}

.main-container {
  display: flex;
  flex: 1;
  min-width: 0;
}

.sidebar {
  display: flex;
  flex-shrink: 0;
}

.main-content {
  flex: 1;
  min-width: 0;
  padding: 20px;
}

@media (max-width: 480px) {
  .main-content {
    padding: 16px;
  }
}

.hide-on-small {
  display: none;
}

@media (min-width: 768px) {
  .hide-on-small {
    display: block;
  }
}
</style>
