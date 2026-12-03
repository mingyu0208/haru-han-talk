// 하루한톡! 서비스 워커: 앱 껍데기(HTML·JS·CSS·글꼴)만 캐시한다.
// - /api/ 와 /haru-photos/(서명 URL 사진)는 절대 캐시하지 않는다: 로그아웃·권한 변경 뒤에도
//   이전 사용자의 데이터나 비공개 사진이 기기에 남는 것을 막기 위해.
const CACHE = "haru-shell-v1";

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/haru-photos/")) return;

  if (req.mode === "navigate") {
    // 화면 이동: 항상 네트워크 우선(새 배포 반영), 오프라인이면 캐시된 앱 껍데기
    e.respondWith(
      fetch(req)
        .then((res) => {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put("/index.html", copy));
          return res;
        })
        .catch(() => caches.match("/index.html")),
    );
    return;
  }
  if (url.pathname.startsWith("/assets/")) {
    // 파일 이름에 내용 해시가 들어 있어 바뀌지 않는다 → 캐시 우선
    e.respondWith(
      caches.match(req).then(
        (hit) =>
          hit ||
          fetch(req).then((res) => {
            if (res.ok) {
              const copy = res.clone();
              caches.open(CACHE).then((c) => c.put(req, copy));
            }
            return res;
          }),
      ),
    );
  }
});

// ---------- 저녁 기록 알림(웹 푸시) ----------
// 서버(reminder)가 보낸 {title, body, url}. 내용에는 일수만 있고 개인 정보는 없다.
self.addEventListener("push", (e) => {
  let d = {};
  try {
    d = e.data ? e.data.json() : {};
  } catch {
    d = {};
  }
  e.waitUntil(
    self.registration.showNotification(d.title || "하루한톡", {
      body: d.body || "오늘 하루를 사진 한 장으로 남겨 보세요",
      icon: "/icon-192.png",
      badge: "/icon-192.png",
      tag: "haru-reminder", // 같은 날 두 번째 알림은 첫 알림을 바꿔치기
      data: { url: d.url },
    }),
  );
});

// 알림을 누르면 카메라로. 같은 출처의 경로("/..."로 시작, "//" 제외)만 연다.
self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const raw = e.notification.data && e.notification.data.url;
  const path = typeof raw === "string" && raw.startsWith("/") && !raw.startsWith("//") ? raw : "/";
  e.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((wins) => {
      const w = wins.find((c) => new URL(c.url).origin === self.location.origin);
      if (w) return w.focus().then((c) => c.navigate(path));
      return self.clients.openWindow(path);
    }),
  );
});
