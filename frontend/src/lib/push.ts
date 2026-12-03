/**
 * 저녁 기록 알림(웹 푸시) 켜기·끄기.
 * - 권한 요청은 사용자가 버튼을 눌렀을 때만 한다(브라우저도 그렇게 요구).
 * - 아이폰은 홈 화면에 추가한 앱에서만 푸시를 받을 수 있다.
 */
import { ApiError, api } from "../api/client";

export function urlBase64ToUint8Array(s: string): Uint8Array<ArrayBuffer> {
  const b64 = (s + "=".repeat((4 - (s.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  const raw = atob(b64);
  const out = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

export const pushSupported = () =>
  typeof window !== "undefined" && "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

/** 서버에 푸시 키가 있는지(없으면 알림 기능이 꺼진 서버) */
export async function serverKey(): Promise<string | null> {
  try {
    return (await api.get<{ public_key: string }>("/push/key")).public_key;
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

export async function enablePush(): Promise<"ok" | "denied" | "unsupported" | "disabled"> {
  if (!pushSupported()) return "unsupported";
  const key = await serverKey();
  if (!key) return "disabled";
  const perm = await Notification.requestPermission();
  if (perm !== "granted") return "denied";
  const reg = await navigator.serviceWorker.ready;
  const sub =
    (await reg.pushManager.getSubscription()) ??
    (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: urlBase64ToUint8Array(key) }));
  const j = sub.toJSON();
  await api.post("/me/push-subscriptions", { endpoint: j.endpoint, keys: j.keys });
  return "ok";
}

export async function disablePush(): Promise<void> {
  if (!pushSupported()) return;
  const reg = await navigator.serviceWorker.getRegistration();
  const sub = await reg?.pushManager.getSubscription();
  if (!sub) return;
  await api.delJson("/me/push-subscriptions", { endpoint: sub.endpoint }).catch(() => {});
  await sub.unsubscribe().catch(() => {});
}

/** 이 기기가 실제로 알림을 받는 중인가(권한 허용 + 브라우저 구독 있음). 로그아웃 때 구독은 해지된다. */
export async function deviceSubscribed(): Promise<boolean> {
  if (!pushSupported() || Notification.permission !== "granted") return false;
  const reg = await navigator.serviceWorker.getRegistration();
  return !!(await reg?.pushManager.getSubscription());
}
