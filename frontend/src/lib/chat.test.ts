import { describe, expect, it } from "vitest";
import type { ChatMessage } from "../api/types";
import { mergeMessages } from "./chat";

const m = (id: string, read = false): ChatMessage =>
  ({ id, mine: true, body: id, image_url: null, thumb_url: null, at: "2026-12-04T00:00:00Z", read });

describe("메시지 합치기", () => {
  it("예전 메시지는 남기고, 같은 id는 새 읽음 표시로, 새 것은 뒤에", () => {
    const cur = [m("old"), m("a"), m("b")];
    const got = mergeMessages(cur, [m("a", true), m("b", true), m("c")]);
    expect(got.map((x) => [x.id, x.read])).toEqual([["old", false], ["a", true], ["b", true], ["c", false]]);
  });
  it("새 것이 없으면 그대로", () => {
    const cur = [m("a")];
    expect(mergeMessages(cur, [])).toEqual(cur);
  });
});
