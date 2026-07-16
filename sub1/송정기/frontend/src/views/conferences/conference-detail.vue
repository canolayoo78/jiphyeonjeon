<template>
  <section class="detail-page">
    <div v-if="state.loading" class="page-loading-overlay">
      <div class="spinner"></div>
    </div>

    <div v-else-if="state.conference" class="detail-card">
      <h2>{{ state.conference.title }}</h2>
      <p class="detail-description">{{ state.conference.description }}</p>

      <dl class="detail-grid">
        <div>
          <dt>참여 인원</dt>
          <dd>{{ state.conference.participant_count }}명</dd>
        </div>
        <div>
          <dt>진행 상태</dt>
          <dd>{{ state.conference.is_active ? '진행중' : '종료' }}</dd>
        </div>
        <div>
          <dt>카테고리 ID</dt>
          <dd>{{ state.conference.conference_category }}</dd>
        </div>
        <div>
          <dt>방장 ID</dt>
          <dd>{{ state.conference.owner_id }}</dd>
        </div>
      </dl>
    </div>

    <div v-else class="empty-state">
      {{ state.error || '회의 정보를 찾을 수 없습니다.' }}
    </div>
  </section>
</template>

<style scoped>
.detail-page {
  position: relative;
  min-height: 320px;
}

.detail-card {
  background: white;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  padding: 24px;
  box-shadow: 0 6px 20px rgba(15, 23, 42, 0.08);
}

.detail-card h2 {
  margin-top: 0;
}

.detail-description {
  color: #374151;
  line-height: 1.6;
}

.detail-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
  margin-top: 20px;
}

.detail-grid div {
  background: #f8fafc;
  border-radius: 8px;
  padding: 14px;
}

.detail-grid dt {
  font-size: 12px;
  color: #6b7280;
}

.detail-grid dd {
  margin: 6px 0 0;
  font-weight: 700;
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

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.empty-state {
  padding: 48px 0;
  text-align: center;
  color: #6b7280;
}
</style>

<script>
import { onMounted, onUnmounted, reactive, watch } from 'vue'
import { useStore } from 'vuex'
import { useRoute } from 'vue-router'

import { requestConferenceDetail } from '@/common/api/conferenceAPI'

export default {
  name: 'ConferenceDetail',

  setup () {
    const route = useRoute()
    const store = useStore()
    const state = reactive({
      conferenceId: '',
      conference: null,
      loading: false,
      error: ''
    })

    const fetchConferenceDetail = async () => {
      state.loading = true
      state.error = ''
      try {
        const { data } = await requestConferenceDetail(state.conferenceId)
        state.conference = data
      } catch (e) {
        state.conference = null
        state.error = '회의 정보를 불러오지 못했습니다.'
      } finally {
        state.loading = false
      }
    }

    onMounted(() => {
      store.commit('menuStore/setMenuActiveMenuName', 'home')
    })

    // 라우트 파라미터(conferenceId) 변경 시 재조회 — onMounted 1회로는 재조회되지 않는다.
    watch(
      () => route.params.conferenceId,
      conferenceId => {
        if (!conferenceId) return
        state.conferenceId = conferenceId
        fetchConferenceDetail()
      },
      { immediate: true }
    )

    onUnmounted(() => {
      state.conferenceId = ''
      state.conference = null
    })

    return { state }
  }
}
</script>
