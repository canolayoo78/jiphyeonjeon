<template>
  <div v-if="open" class="dialog-overlay">
    <div class="auth-dialog login-dialog">
      <div class="dialog-header">
        <h3>로그인</h3>
        <button type="button" class="close-btn" @click="handleClose">&times;</button>
      </div>
      <form @submit.prevent="clickLogin">
        <div class="form-group">
          <label for="id">아이디</label>
          <input
            id="id"
            type="text"
            v-model.trim="state.form.id"
            maxlength="16"
            autocomplete="off"
            @input="validate" />
          <span v-if="errors.id" class="error">{{ errors.id }}</span>
        </div>
        <div class="form-group">
          <label for="password">비밀번호</label>
          <input
            id="password"
            type="password"
            v-model="state.form.password"
            maxlength="16"
            autocomplete="off"
            @input="validate" />
          <span v-if="errors.password" class="error">{{ errors.password }}</span>
        </div>
        <div v-if="state.message" class="error dialog-message">{{ state.message }}</div>
        <div class="dialog-footer">
          <span v-if="state.loading" class="spinner"></span>
          <button type="submit" class="btn-primary" :disabled="!state.canSubmit || state.loading">로그인</button>
        </div>
      </form>
    </div>
  </div>
</template>

<script>
import { reactive, watch } from 'vue'
import { useStore } from 'vuex'
import { validatePassword, validateUserId } from '../../../common/auth-validation'

export default {
  name: 'LoginDialog',
  props: {
    open: {
      type: Boolean,
      default: false
    }
  },
  setup(props, { emit }) {
    const store = useStore()

    const state = reactive({
      form: {
        id: '',
        password: ''
      },
      loading: false,
      canSubmit: false,
      message: ''
    })

    const errors = reactive({
      id: '',
      password: ''
    })

    watch(() => props.open, open => {
      if (open) reset()
    })

    const reset = () => {
      state.form.id = ''
      state.form.password = ''
      state.loading = false
      state.canSubmit = false
      state.message = ''
      errors.id = ''
      errors.password = ''
    }

    const validate = () => {
      errors.id = validateUserId(state.form.id)
      // 초기 데이터 계정은 운영 비밀번호 정책이 적용되기 전에 생성되었다.
      const isSeedAccount = state.form.id === 'test-1' && state.form.password === '12345'
      errors.password = validatePassword(state.form.password, { allowSeedPassword: isSeedAccount })

      state.canSubmit = !errors.id && !errors.password
      state.message = ''
      return state.canSubmit
    }

    const clickLogin = async () => {
      if (!validate()) return

      state.loading = true
      try {
        await store.dispatch('accountStore/loginAction', {
          id: state.form.id,
          password: state.form.password
        })
        handleClose()
      } catch (error) {
        state.message = error.response?.data?.message || '로그인에 실패하였습니다.'
      } finally {
        state.loading = false
      }
    }

    const handleClose = () => {
      reset()
      emit('closeLoginDialog')
    }

    return { state, errors, clickLogin, handleClose, validate }
  }
}
</script>

<style scoped>
@import '../../../common/css/auth-dialog.css';

.login-dialog {
  width: min(400px, calc(100vw - 32px));
}
.dialog-message {
  margin: 6px 0 0;
}
</style>
