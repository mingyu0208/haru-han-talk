/** 서버의 비밀번호 정책 거부 이유(WEAK_PASSWORD.reason) → 안내 문구. 가입과 비밀번호 바꾸기가 같이 쓴다. */
export const WEAK_PASSWORD: Record<string, string> = {
  TOO_SHORT: "비밀번호는 10자 이상이어야 해요.",
  TOO_LONG: "비밀번호는 72자까지 쓸 수 있어요.",
  TOO_COMMON: "너무 흔한 비밀번호예요. 다른 걸로 정해 주세요.",
  CONTAINS_HANDLE: "비밀번호에 아이디를 넣을 수 없어요.",
};
