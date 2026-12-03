import { describe, expect, it } from "vitest";
import { urlBase64ToUint8Array } from "./push";

describe("푸시 공개키 변환", () => {
  it("base64url(패딩 없음)을 바이트로", () => {
    expect(Array.from(urlBase64ToUint8Array("AQID"))).toEqual([1, 2, 3]);
    expect(Array.from(urlBase64ToUint8Array("-_8"))).toEqual([251, 255]);
    expect(Array.from(urlBase64ToUint8Array("AQ"))).toEqual([1]);
  });
});
