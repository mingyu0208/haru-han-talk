import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  build: {
    // 작은 파일도 data: URI로 넣지 않는다 → CSP에서 data: 를 허용할 필요가 없다
    assetsInlineLimit: 0,
    sourcemap: false, // 운영 빌드에 원본 코드를 내보내지 않음
  },
  test: {
    include: ["src/**/*.test.ts"],
    environment: "node",
  },
});
