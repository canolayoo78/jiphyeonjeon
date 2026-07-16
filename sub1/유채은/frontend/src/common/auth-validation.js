const PASSWORD_PATTERN = /^(?=.*[A-Za-z])(?=.*\d)(?=.*[^A-Za-z\d]).+$/

export const validateUserId = (userId, requiredMessage = '아이디를 입력해야 합니다.') => {
  if (!userId) return requiredMessage
  if (userId.length > 16) return '최대 16자까지 입력 가능합니다.'
  return ''
}

export const validatePassword = (password, { allowSeedPassword = false } = {}) => {
  if (!password) return '비밀번호를 입력해야 합니다.'
  if (!allowSeedPassword && password.length < 9) return '최소 9 글자를 입력해야 합니다.'
  if (password.length > 16) return '최대 16자까지 입력 가능합니다.'
  if (!allowSeedPassword && !PASSWORD_PATTERN.test(password)) {
    return '비밀번호는 영문, 숫자, 특수문자가 조합되어야 합니다.'
  }
  return ''
}
