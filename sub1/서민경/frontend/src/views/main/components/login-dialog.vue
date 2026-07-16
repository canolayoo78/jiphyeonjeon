<template>
  <div v-if="state.dialogVisible" class="login-dialog-overlay">
    <div class="login-dialog">
      <div class="login-dialog-header">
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

const passwordPattern = /^(?=.*[A-Za-z])(?=.*\d)(?=.*[^A-Za-z\d]).+$/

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
      dialogVisible: props.open,
      loading: false,
      canSubmit: false,
      message: ''
    })

    const errors = reactive({
      id: '',
      password: ''
    })

    watch(() => props.open, newVal => {
      state.dialogVisible = newVal
      if (newVal) reset()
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
      if (!state.form.id) errors.id = '아이디를 입력해야 합니다.'
      else if (state.form.id.length > 16) errors.id = '최대 16자까지 입력 가능합니다.'
      else errors.id = ''

      const isSeedAccount = state.form.id === 'test-1' && state.form.password === '12345'

      if (!state.form.password) errors.password = '비밀번호를 입력해야 합니다.'
      else if (!isSeedAccount && state.form.password.length < 9) errors.password = '최소 9 글자를 입력해야 합니다.'
      else if (state.form.password.length > 16) errors.password = '최대 16자까지 입력 가능합니다.'
      else if (!isSeedAccount && !passwordPattern.test(state.form.password)) errors.password = '비밀번호는 영문, 숫자, 특수문자가 조합되어야 합니다.'
      else errors.password = ''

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
.login-dialog-overlay {
  position: fixed;
  inset: 0;
  z-index: 1000;
  background: rgba(0, 0, 0, 0.45);
  display: flex;
  justify-content: center;
  align-items: center;
}
.login-dialog {
  background: white;
  padding: 22px;
  width: min(400px, calc(100vw - 32px));
  border-radius: 8px;
  box-shadow: 0 12px 30px rgba(0, 0, 0, 0.18);
}
.login-dialog-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
}
.login-dialog-header h3 {
  margin: 0;
  font-size: 20px;
}
.close-btn {
  background: none;
  border: none;
  font-size: 26px;
  cursor: pointer;
}
.form-group {
  margin-bottom: 16px;
}
.form-group label {
  display: block;
  margin-bottom: 6px;
  font-weight: 600;
}
.form-group input {
  box-sizing: border-box;
  width: 100%;
  height: 38px;
  padding: 8px 10px;
  border: 1px solid #cfd4dc;
  border-radius: 4px;
}
.error {
  color: #d93025;
  font-size: 12px;
  margin-top: 5px;
  display: block;
}
.dialog-message {
  margin: 6px 0 0;
}
.dialog-footer {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 10px;
  margin-top: 18px;
}
.btn-primary {
  min-width: 100px;
  height: 40px;
  background-color: #409eff;
  color: white;
  border: none;
  border-radius: 4px;
  cursor: pointer;
}
.btn-primary:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}
.spinner {
  width: 18px;
  height: 18px;
  border: 2px solid #d6e4ff;
  border-top-color: #409eff;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
