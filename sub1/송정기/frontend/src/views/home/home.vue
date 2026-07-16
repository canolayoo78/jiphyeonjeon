<template>
  <section class="home-page">
    <div v-if="state.loading" class="page-loading-overlay">
      <div class="spinner"></div>
    </div>

    <div v-if="!state.loading && state.error" class="empty-state">
      {{ state.error }}
    </div>

    <div v-else-if="!state.loading && !state.conferences.length" class="empty-state">
      조회된 방이 없습니다.
    </div>

    <el-scrollbar v-else class="infinite-list">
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
    </el-scrollbar>
  </section>
</template>

<style scoped>
.home-page {
  position: relative;
  min-height: calc(100vh - 220px);
}

.infinite-list {
  height: 100%;
}

.infinite-list-content {
  padding-left: 0;
  margin: 0;
  list-style: none;
}

@media (min-width: 701px) and (max-width: 1269px) {
  .infinite-list {
    min-width: 700px;
  }
}

@media (min-width: 1270px) {
  .infinite-list {
    min-width: 1021px;
  }
}

.infinite-list .infinite-list-item {
  min-width: 335px;
  max-width: 25%;
  display: inline-block;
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

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>

<script>
import { onMounted, reactive, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { requestConferenceList } from '@/common/api/conferenceAPI'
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
      } catch (e) {
        state.conferences = []
        state.error = '방 목록을 불러오지 못했습니다.'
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
