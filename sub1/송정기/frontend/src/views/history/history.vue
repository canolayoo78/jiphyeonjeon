<template>
  <section class="history-page">
    <div v-if="state.loading" class="page-loading-overlay">
      <div class="spinner"></div>
    </div>

    <div v-if="!state.loading && state.error" class="empty-state">
      {{ state.error }}
    </div>

    <div v-else-if="!state.loading && !state.items.length" class="empty-state">
      지난 회의 이력이 없습니다.
    </div>

    <ul v-else class="history-list">
      <li v-for="item in state.items" :key="`${item.conference_id}-${item.inserted_time}`" class="history-item">
        <strong>{{ item.conference_title }}</strong>
        <span>{{ actionLabel(item.action) }}</span>
        <time>{{ formatTime(item.inserted_time) }}</time>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.history-page {
  position: relative;
  min-height: 320px;
}

.history-list {
  list-style: none;
  margin: 0;
  padding: 0;
}

.history-item {
  display: grid;
  grid-template-columns: 1.6fr 120px 180px;
  gap: 16px;
  align-items: center;
  padding: 16px 18px;
  margin-bottom: 12px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #f8fafc;
}

.page-loading-overlay {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(255, 255, 255, 0.78);
}

.spinner {
  width: 40px;
  height: 40px;
  border: 4px solid #dbeafe;
  border-top-color: #409eff;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

.empty-state {
  padding: 48px 0;
  text-align: center;
  color: #6b7280;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>

<script>
import { onMounted, reactive } from 'vue'
import { useStore } from 'vuex'

import { requestHistoryList } from '@/common/api/historyAPI'

const ACTION_LABELS = {
  0: 'CREATE',
  1: 'JOIN',
  2: 'EXIT'
}

export default {
  name: 'History',

  setup () {
    const store = useStore()
    const state = reactive({
      items: [],
      loading: false,
      error: ''
    })

    const fetchHistory = async () => {
      state.loading = true
      state.error = ''
      try {
        const { data } = await requestHistoryList()
        state.items = data
      } catch (e) {
        state.items = []
        state.error = '지난 회의 이력을 불러오지 못했습니다.'
      } finally {
        state.loading = false
      }
    }

    const actionLabel = action => ACTION_LABELS[action] || 'UNKNOWN'

    const formatTime = value => {
      const date = new Date(value)
      if (Number.isNaN(date.getTime())) return '-'
      return date.toLocaleString('ko-KR')
    }

    onMounted(() => {
      store.commit('menuStore/setMenuActiveMenuName', 'history')
      fetchHistory()
    })

    return { state, actionLabel, formatTime }
  }
}
</script>
