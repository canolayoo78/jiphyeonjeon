<template>
  <section class="home-page">
    <div v-if="state.loading" class="page-loading-overlay">
      <div class="spinner"></div>
    </div>

    <div v-if="!state.loading && state.error" class="empty-state error-state">
      {{ state.error }}
      <button type="button" class="retry-button" @click="fetchConferenceList">다시 시도</button>
    </div>

    <div v-else-if="!state.loading && !state.conferences.length" class="empty-state">
      조회된 방이 없습니다.
    </div>

    <div v-else class="conference-list">
      <ul class="infinite-list-content">
        <li
          v-for="conferenceItem in state.conferences"
          :key="conferenceItem.id"
          class="infinite-list-item"
          @click="clickConference(conferenceItem.id)"
        >
          <conference
            :title="conferenceItem.title"
            :desc="conferenceItem.description"
            :thumbnail-url="conferenceItem.thumbnail_url"
            :participant-count="conferenceItem.participant_count"
            :is-active="conferenceItem.is_active"
          />
        </li>
      </ul>
    </div>
  </section>
</template>

<style scoped>
.home-page {
  position: relative;
  min-height: calc(100vh - 220px);
}

.infinite-list-content {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(280px, 100%), 1fr));
  gap: 24px 16px;
  padding: 0;
  margin: 0;
  list-style: none;
}

.infinite-list-item {
  min-width: 0;
  cursor: pointer;
}

.page-loading-overlay {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(255, 255, 255, 0.78);
  z-index: 10;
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

.error-state {
  color: #b42318;
}

.retry-button {
  display: block;
  margin: 16px auto 0;
  padding: 8px 16px;
  border: 0;
  border-radius: 6px;
  background: #409eff;
  color: #fff;
  cursor: pointer;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>

<script>
import { onMounted, reactive, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { requestConferenceList } from '@/common/api/accountAPI'
import Conference from './components/conference'

export default {
  name: 'Home',

  components: {
    Conference
  },

  setup () {
    const route = useRoute()
    const router = useRouter()

    const state = reactive({
      conferences: [],
      keyword: '',
      loading: false,
      error: ''
    })

    const syncFromRoute = () => {
      state.keyword = route.query.q || ''
    }

    const fetchConferenceList = async () => {
      state.loading = true
      state.error = ''
      try {
        const { data } = await requestConferenceList({
          keyword: state.keyword || undefined
        })
        state.conferences = data
      } catch (error) {
        state.conferences = []
        state.error = error.response?.data?.message || '방 목록을 불러오지 못했습니다.'
      } finally {
        state.loading = false
      }
    }

    const clickConference = id => {
      router.push({
        name: 'conference-detail',
        params: { conferenceId: id }
      })
    }

    onMounted(() => {
      syncFromRoute()
      fetchConferenceList()
    })

    watch(() => route.query, () => {
      syncFromRoute()
      fetchConferenceList()
    })

    return { state, fetchConferenceList, clickConference }
  }
}
</script>
