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
import { validatePassword, validateUserId } from '../../../common/auth-validation'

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

      errors.user_id = validateUserId(state.form.user_id, '필수 입력 항목입니다.')
      errors.password = validatePassword(state.form.password)
      errors.passwordConfirm = validatePassword(state.passwordConfirm)
      if (!errors.passwordConfirm && state.passwordConfirm !== state.form.password) {
        errors.passwordConfirm = '입력한 비밀번호와 일치하지 않습니다.'
      }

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
@import '../../../common/css/auth-dialog.css';

.inline-field {
  display: flex;
  gap: 8px;
}
.inline-field input {
  flex: 1;
}
.dialog-message.error {
  color: #d93025;
}
.dialog-message.success {
  color: #15803d;
}
.btn-secondary {
  border: none;
  border-radius: 4px;
  cursor: pointer;
}
.btn-primary { min-width: 120px; }
.btn-secondary {
  width: 92px;
  height: 38px;
  background: #f0f2f5;
  color: #1f2937;
}
</style>
