<template>
  <div class="main-sidebar" :style="{ width: width }">
    <div class="hide-on-small">
      <ul class="menu-vertical">
        <li
          v-for="item in state.menuItems"
          :key="item.key"
          :class="{ active: item.key === state.activeMenu }"
          @click="menuSelect(item)">
          <i v-if="item.icon" :class="['ic', item.icon]"></i>
          <span>{{ item.title }}</span>
        </li>
      </ul>
    </div>
  </div>
</template>

<script>
import { reactive, computed } from 'vue'
import { useStore } from 'vuex'
import { useRouter } from 'vue-router'

export default {
  name: 'MainSidebar',
  props: {
    width: {
      type: String,
      default: '240px'
    }
  },
  setup() {
    const store = useStore()
    const router = useRouter()

    const state = reactive({
      activeMenu: computed(() => store.getters['menuStore/getActiveMenu']),
      menuItems: computed(() => {
        const menus = store.getters['menuStore/getMenus']
        const isAuthenticated = store.getters['accountStore/isAuthenticated']
        return Object.keys(menus)
          .filter(key => key === 'home' || isAuthenticated)
          .map(key => ({
            key,
            icon: menus[key].icon,
            title: menus[key].name
          }))
      })
    })

    const menuSelect = (item) => {
      store.commit('menuStore/setMenuActiveMenuName', item.key)
      router.push({ name: item.key })
    }

    return { state, menuSelect }
  }
}
</script>

<style scoped>
.main-sidebar {
  padding: 10px;
  background-color: #f5f5f5;
}
.hide-on-small {
  height: 100%;
}
.menu-vertical {
  list-style: none;
  padding: 0;
  margin: 0;
  height: 100%;
  overflow-y: auto;
}
.menu-vertical li {
  padding: 10px;
  cursor: pointer;
  display: flex;
  align-items: center;
}
.menu-vertical li.active {
  background-color: #409eff;
  color: white;
}
.menu-vertical li .ic {
  margin-right: 10px;
}
</style>
