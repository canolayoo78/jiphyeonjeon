<template>
  <div class="app-shell">
    <header class="topbar">
      <button class="brand" @click="goHome"><i>S</i><strong>SyncUp</strong><small>MEET</small></button>
      <nav>
        <RouterLink to="/">회의실</RouterLink>
        <RouterLink v-if="authenticated" to="/history">지난 회의</RouterLink>
      </nav>
      <div class="account-actions">
        <template v-if="authenticated">
          <span class="user-name">{{ user?.name }}님</span>
          <button class="primary small" @click="openCreate">+ 새 회의</button>
          <button class="ghost" @click="logout">로그아웃</button>
        </template>
        <template v-else>
          <button class="ghost" @click="dialog = 'register'">회원가입</button>
          <button class="primary small" @click="dialog = 'login'">로그인</button>
        </template>
      </div>
    </header>

    <main><RouterView /></main>

    <footer class="site-footer"><strong><i>S</i> SyncUp</strong><span>더 가까운 협업을 위한 온라인 미팅 스페이스</span><small>© 2026 SyncUp</small></footer>

    <div v-if="dialog" class="modal-backdrop" @click.self="closeDialog">
      <section class="modal" role="dialog" aria-modal="true">
        <button class="modal-close" aria-label="닫기" @click="closeDialog">×</button>

        <form v-if="dialog === 'login'" @submit.prevent="login">
          <span class="eyebrow">WELCOME BACK</span><h2>다시 만나서 반가워요</h2><p>계정으로 로그인하고 팀과 연결하세요.</p>
          <label>아이디<input v-model.trim="loginForm.id" autocomplete="username" required /></label>
          <label>비밀번호<input v-model="loginForm.password" type="password" autocomplete="current-password" required /></label>
          <div class="sample-account">테스트 계정 <b>test-1</b> / <b>12345</b></div>
          <p v-if="error" class="form-error">{{ error }}</p>
          <button class="primary wide" :disabled="loading">{{ loading ? '로그인 중…' : '로그인' }}</button>
          <button type="button" class="switch-link" @click="dialog = 'register'; error = ''">계정이 없나요? 회원가입</button>
        </form>

        <form v-else-if="dialog === 'register'" @submit.prevent="register">
          <span class="eyebrow">JOIN SYNCUP</span><h2>팀과 만날 준비를 해볼까요?</h2><p>기본 정보를 입력해 계정을 만들어주세요.</p>
          <div class="form-row"><label>이름<input v-model.trim="registerForm.name" required /></label><label>아이디<input v-model.trim="registerForm.userId" maxlength="16" required /></label></div>
          <label>비밀번호<input v-model="registerForm.password" type="password" minlength="5" required /></label>
          <div class="form-row"><label>부서<input v-model.trim="registerForm.department" /></label><label>직책<input v-model.trim="registerForm.position" /></label></div>
          <p v-if="error" class="form-error">{{ error }}</p>
          <button class="primary wide" :disabled="loading">{{ loading ? '가입 중…' : '회원가입' }}</button>
          <button type="button" class="switch-link" @click="dialog = 'login'; error = ''">이미 계정이 있나요? 로그인</button>
        </form>

        <form v-else @submit.prevent="createMeeting">
          <span class="eyebrow">NEW MEETING</span><h2>새 회의 만들기</h2><p>주제를 정하고 팀원을 초대해 바로 시작하세요.</p>
          <label>회의 제목<input v-model.trim="createForm.title" maxlength="100" placeholder="예: 주간 프로덕트 싱크" required /></label>
          <label>설명<textarea v-model.trim="createForm.description" rows="4" maxlength="500" placeholder="이번 회의에서 나눌 이야기를 적어주세요."></textarea></label>
          <label>카테고리<select v-model.number="createForm.conferenceCategory"><option :value="1">업무</option><option :value="2">교육</option><option :value="3">기타</option></select></label>
          <p v-if="error" class="form-error">{{ error }}</p>
          <button class="primary wide" :disabled="loading">{{ loading ? '준비 중…' : '회의 시작하기' }}</button>
        </form>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useStore } from 'vuex'
import { authApi, meetingApi } from './api'

const store = useStore(), router = useRouter()
const dialog = ref(''), loading = ref(false), error = ref('')
const authenticated = computed(() => store.getters.authenticated)
const user = computed(() => store.state.user)
const loginForm = reactive({ id: '', password: '' })
const registerForm = reactive({ name: '', userId: '', password: '', department: '', position: '' })
const createForm = reactive({ title: '', description: '', conferenceCategory: 1 })

const closeDialog = () => { dialog.value = ''; error.value = '' }
const goHome = () => router.push('/')
const openCreate = () => { if (!authenticated.value) dialog.value = 'login'; else dialog.value = 'create' }
const login = async () => { loading.value = true; error.value = ''; try { await store.dispatch('login', loginForm); closeDialog() } catch (e) { error.value = e.response?.data?.message || '로그인에 실패했습니다.' } finally { loading.value = false } }
const register = async () => { loading.value = true; error.value = ''; try { await authApi.register(registerForm); dialog.value = 'login' } catch (e) { error.value = e.response?.data?.message || '회원가입에 실패했습니다.' } finally { loading.value = false } }
const createMeeting = async () => { loading.value = true; error.value = ''; try { const { data } = await meetingApi.create(createForm); closeDialog(); await router.push({ name: 'meeting', params: { conferenceId: data.id } }) } catch (e) { error.value = e.response?.data?.message || '회의를 만들지 못했습니다.' } finally { loading.value = false } }
const logout = async () => { await store.dispatch('logout'); router.push('/') }
onMounted(() => { store.dispatch('initialize'); window.addEventListener('open-create-meeting', openCreate) })
onBeforeUnmount(() => window.removeEventListener('open-create-meeting', openCreate))
</script>
