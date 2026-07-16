<template>
  <div v-if="open" class="dialog-overlay">
    <div class="auth-dialog">
      <div class="dialog-header">
        <h3>회원가입</h3>
        <button type="button" class="close-btn" @click="handleClose">&times;</button>
      </div>

      <form @submit.prevent="clickRegister">
        <div class="form-group">
          <label for="department">소속</label>
          <input id="department" type="text" v-model.trim="state.form.department" maxlength="30" @input="validateForm" />
          <span v-if="errors.department" class="error">{{ errors.department }}</span>
        </div>

        <div class="form-group">
          <label for="position">직책</label>
          <input id="position" type="text" v-model.trim="state.form.position" maxlength="30" @input="validateForm" />
          <span v-if="errors.position" class="error">{{ errors.position }}</span>
        </div>

        <div class="form-group">
          <label for="name">이름</label>
          <input id="name" type="text" v-model.trim="state.form.name" maxlength="30" @input="validateForm" />
          <span v-if="errors.name" class="error">{{ errors.name }}</span>
        </div>

        <div class="form-group">
          <label for="userId">아이디</label>
          <div class="inline-field">
            <input id="userId" type="text" v-model.trim="state.form.user_id" maxlength="16" @input="onUserIdInput" />
            <button type="button" class="btn-secondary" :disabled="!state.form.user_id || !!errors.user_id" @click="checkUserId">
              중복 확인
            </button>
          </div>
          <span v-if="errors.user_id" class="error">{{ errors.user_id }}</span>
          <span v-if="state.userIdChecked && !errors.user_id" class="success">사용 가능한 아이디입니다.</span>
        </div>

        <div class="form-group">
          <label for="password">비밀번호</label>
          <input id="password" type="password" v-model="state.form.password" maxlength="16" @input="validateForm" />
          <span v-if="errors.password" class="error">{{ errors.password }}</span>
        </div>

        <div class="form-group">
          <label for="passwordConfirm">비밀번호 확인</label>
          <input id="passwordConfirm" type="password" v-model="state.passwordConfirm" maxlength="16" @input="validateForm" />
          <span v-if="errors.passwordConfirm" class="error">{{ errors.passwordConfirm }}</span>
        </div>

        <div v-if="state.message" :class="['dialog-message', state.messageType]">{{ state.message }}</div>

        <div class="dialog-footer">
          <span v-if="state.loading" class="spinner"></span>
          <button type="submit" class="btn-primary" :disabled="!state.canSubmit || state.loading">가입하기</button>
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
  name: 'RegisterDialog',
  props: {
    open: {
      type: Boolean,
      default: false
    }
  },
  setup(props, { emit }) {
    const store = useStore()

    const initialForm = () => ({
      department: '',
      position: '',
      name: '',
      user_id: '',
      password: ''
    })

    const state = reactive({
      form: initialForm(),
      passwordConfirm: '',
      userIdChecked: false,
      loading: false,
      canSubmit: false,
      message: '',
      messageType: 'success'
    })

    const errors = reactive({
      department: '',
      position: '',
      name: '',
      user_id: '',
      password: '',
      passwordConfirm: ''
    })

    watch(() => props.open, value => {
      if (value) reset()
    })

    const reset = () => {
      state.form = initialForm()
      state.passwordConfirm = ''
      state.userIdChecked = false
      state.loading = false
      state.canSubmit = false
      state.message = ''
      Object.keys(errors).forEach(key => { errors[key] = '' })
    }

    const validateText = (key, required) => {
      const value = state.form[key]
      if (required && !value) return '필수 입력 항목입니다.'
      if (value.length > 30) return '최대 30자까지 입력 가능합니다.'
      return ''
    }

    const validateForm = () => {
      errors.department = validateText('department', false)
      errors.position = validateText('position', false)
      errors.name = validateText('name', true)

      if (!state.form.user_id) errors.user_id = '필수 입력 항목입니다.'
      else if (state.form.user_id.length > 16) errors.user_id = '최대 16자까지 입력 가능합니다.'
      else errors.user_id = ''

      if (!state.form.password) errors.password = '필수 입력 항목입니다.'
      else if (state.form.password.length < 9) errors.password = '최소 9 글자를 입력해야 합니다.'
      else if (state.form.password.length > 16) errors.password = '최대 16 글자까지 입력 가능합니다.'
      else if (!passwordPattern.test(state.form.password)) errors.password = '비밀번호는 영문, 숫자, 특수문자가 조합되어야 합니다.'
      else errors.password = ''

      if (!state.passwordConfirm) errors.passwordConfirm = '필수 입력 항목입니다.'
      else if (state.passwordConfirm.length < 9) errors.passwordConfirm = '최소 9 글자를 입력해야 합니다.'
      else if (state.passwordConfirm.length > 16) errors.passwordConfirm = '최대 16 글자까지 입력 가능합니다.'
      else if (!passwordPattern.test(state.passwordConfirm)) errors.passwordConfirm = '비밀번호는 영문, 숫자, 특수문자가 조합되어야 합니다.'
      else if (state.passwordConfirm !== state.form.password) errors.passwordConfirm = '입력한 비밀번호와 일치하지 않습니다.'
      else errors.passwordConfirm = ''

      state.canSubmit = Object.values(errors).every(error => !error) && state.userIdChecked
      return state.canSubmit
    }

    const onUserIdInput = () => {
      state.userIdChecked = false
      state.message = ''
      validateForm()
    }

    const checkUserId = async () => {
      validateForm()
      if (errors.user_id) return

      try {
        await store.dispatch('accountStore/checkUserIdAction', state.form.user_id)
        state.userIdChecked = true
        state.message = '사용 가능한 아이디입니다.'
        state.messageType = 'success'
      } catch (error) {
        state.userIdChecked = false
        errors.user_id = error.response?.data?.message || '이미 존재하는 아이디입니다.'
      }
      validateForm()
    }

    const clickRegister = async () => {
      if (!validateForm()) return

      state.loading = true
      state.message = ''
      try {
        await store.dispatch('accountStore/registerAction', state.form)
        state.message = '회원가입이 완료되었습니다.'
        state.messageType = 'success'
        window.alert('회원가입이 완료되었습니다.')
        handleClose()
      } catch (error) {
        state.message = error.response?.data?.message || '회원가입에 실패하였습니다.'
        state.messageType = 'error'
      } finally {
        state.loading = false
      }
    }

    const handleClose = () => {
      reset()
      emit('closeRegisterDialog')
    }

    return { state, errors, checkUserId, onUserIdInput, validateForm, clickRegister, handleClose }
  }
}
</script>

<style scoped>
.dialog-overlay {
  position: fixed;
  inset: 0;
  z-index: 1000;
  background: rgba(0, 0, 0, 0.45);
  display: flex;
  justify-content: center;
  align-items: center;
}
.auth-dialog {
  background: #fff;
  width: min(460px, calc(100vw - 32px));
  max-height: calc(100vh - 48px);
  overflow-y: auto;
  padding: 22px;
  border-radius: 8px;
  box-shadow: 0 12px 30px rgba(0, 0, 0, 0.18);
}
.dialog-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 18px;
}
.dialog-header h3 {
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
  margin-bottom: 14px;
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
.inline-field {
  display: flex;
  gap: 8px;
}
.inline-field input {
  flex: 1;
}
.error,
.success {
  display: block;
  margin-top: 5px;
  font-size: 12px;
}
.error {
  color: #d93025;
}
.success {
  color: #15803d;
}
.dialog-message {
  margin: 10px 0;
  font-size: 13px;
}
.dialog-message.error {
  color: #d93025;
}
.dialog-message.success {
  color: #15803d;
}
.dialog-footer {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 10px;
  margin-top: 18px;
}
.btn-primary,
.btn-secondary {
  border: none;
  border-radius: 4px;
  cursor: pointer;
}
.btn-primary {
  min-width: 120px;
  height: 40px;
  background: #409eff;
  color: white;
}
.btn-secondary {
  width: 92px;
  height: 38px;
  background: #f0f2f5;
  color: #1f2937;
}
button:disabled {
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
  to { transform: rotate(360deg); }
}
</style>
