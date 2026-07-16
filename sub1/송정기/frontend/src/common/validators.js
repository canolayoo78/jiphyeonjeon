// 로그인/회원가입 다이얼로그가 공유하는 비밀번호 검증 규칙.
// 규칙(스펙): 최소 9자 · 최대 16자 · 영문/숫자/특수문자 조합.

export const PASSWORD_MIN = 9;
export const PASSWORD_MAX = 16;
export const PASSWORD_PATTERN = /^(?=.*[A-Za-z])(?=.*\d)(?=.*[^A-Za-z\d]).+$/;

export const PASSWORD_MESSAGES = {
  min: '최소 9 글자를 입력해야 합니다.',
  max: '최대 16자까지 입력 가능합니다.',
  pattern: '비밀번호는 영문, 숫자, 특수문자가 조합되어야 합니다.'
};

// 비어있지 않은 비밀번호의 형식을 검증해 에러 메시지(없으면 '')를 돌려준다.
// 필수(빈 값) 메시지는 화면마다 문구가 달라 호출부에서 처리한다.
export function validatePasswordFormat (value) {
  if (value.length < PASSWORD_MIN) return PASSWORD_MESSAGES.min;
  if (value.length > PASSWORD_MAX) return PASSWORD_MESSAGES.max;
  if (!PASSWORD_PATTERN.test(value)) return PASSWORD_MESSAGES.pattern;
  return '';
}
