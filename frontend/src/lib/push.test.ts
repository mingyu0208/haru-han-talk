import { afterEach, describe, expect, it, vi } from "vitest";
import { deviceSubscribed, urlBase64ToUint8Array } from "./push";

describe("푸시 공개키 변환", () => {
  it("base64url(패딩 없음)을 바이트로", () => {
    expect(Array.from(urlBase64ToUint8Array("AQID"))).toEqual([1, 2, 3]);
    expect(Array.from(urlBase64ToUint8Array("-_8"))).toEqual([251, 255]);
    expect(Array.from(urlBase64ToUint8Array("AQ"))).toEqual([1]);
  });
});

describe("이 기기의 알림 상태", () => {
  function fakeBrowser(sub: object | null, permission = "granted") {
    vi.stubGlobal("Notification", { permission });
    vi.stubGlobal("PushManager", function PushManager() {});
    vi.stubGlobal("navigator", {
      serviceWorker: { getRegistration: async () => ({ pushManager: { getSubscription: async () => sub } }) },
    });
    vi.stubGlobal("window", globalThis);
  }
  afterEach(() => vi.unstubAllGlobals());

  it("권한이 있어도 이 기기에 구독이 없으면 꺼짐(로그아웃 때 해지된 경우)", async () => {
    fakeBrowser(null);
    expect(await deviceSubscribed()).toBe(false);
  });

  it("구독이 있고 권한이 허용이면 켜짐", async () => {
    fakeBrowser({ endpoint: "https://fcm.googleapis.com/x" });
    expect(await deviceSubscribed()).toBe(true);
  });

  it("권한이 거부면 꺼짐", async () => {
    fakeBrowser({ endpoint: "https://fcm.googleapis.com/x" }, "denied");
    expect(await deviceSubscribed()).toBe(false);
  });
});
