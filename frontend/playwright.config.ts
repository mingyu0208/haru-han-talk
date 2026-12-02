import { defineConfig, devices } from "@playwright/test";

// 실행: ./scripts/e2e.sh (전체 스택을 띄운 뒤 Playwright 컨테이너가 nginx와 같은 네트워크에서 localhost:8080 으로 접속)
// localhost여야 하는 이유: 리프레시 쿠키는 Secure라서 http에서는 localhost에만 저장된다.
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60_000,
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:8080",
    ...devices["Pixel 7"],
    locale: "ko-KR",
    timezoneId: "Asia/Seoul",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium-mobile", use: { browserName: "chromium" } }],
});
