import "pretendard/dist/web/variable/pretendardvariable-dynamic-subset.css";
import "@fontsource/bagel-fat-one/index.css"; // 제목용 글꼴(통통한 기포 느낌). 쓰는 글자 조각만 내려받는다
import "./styles/app.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import { App } from "./App";
import { applyTheme, savedTheme } from "./lib/theme";

applyTheme(savedTheme()); // 첫 화면을 그리기 전에

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);

// PWA: 앱 껍데기(정적 파일)만 캐시한다. API 응답·사진은 서비스 워커가 건드리지 않는다(sw.js).
if (import.meta.env.PROD && "serviceWorker" in navigator) {
  window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
}
