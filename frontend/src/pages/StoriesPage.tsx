import { useRef, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";
import { api } from "../api/client";
import type { Stories, StoryEntry, StoryScope } from "../api/types";
import { StoryPlayer } from "../components/StoryPlayer";
import { Avatar, ErrorBox, Loading } from "../components/ui";
import { relativeTime } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";
import { nextPerson } from "../lib/stories";
import { reducedMotion } from "../lib/streak";

const enc = encodeURIComponent;

/**
 * 피드 스토리: 최근 24시간 기록을 한 사람씩 화면 가득 넘겨 본다.
 * 한 사람을 다 보면 다음 사람으로, 옆으로 쓸면 다음·이전 사람, 마지막 사람 뒤에는 피드로.
 */
export function StoriesPage() {
  const [params] = useSearchParams();
  const scope: StoryScope = params.get("scope") === "following" ? "following" : "all";
  const start = params.get("start") ?? "";
  const nav = useNavigate();
  const loc = useLocation();
  const data = useLoad(() => api.get<Stories>(`/feed/stories?scope=${scope}`), [scope]);
  const people = data.data?.people ?? [];
  const [picked, setPicked] = useState<number | null>(null);
  const at = picked ?? Math.max(0, people.findIndex((p) => p.handle === start));
  const person = people[at];
  const pending = useRef<Promise<unknown>[]>([]);

  async function close() {
    await Promise.allSettled(pending.current); // '봤음'이 저장된 뒤에 피드를 다시 읽도록
    if (loc.key === "default") nav(`/feed${scope === "following" ? "?scope=following" : ""}`, { replace: true });
    else nav(-1);
  }
  function move(dir: 1 | -1) {
    const j = nextPerson(at, people.length, dir);
    if (j === null) void close();
    else setPicked(j);
  }
  function seen(item: StoryEntry) {
    if (!person) return;
    pending.current.push(
      api.post("/feed/stories/seen", { handle: person.handle, until: item.published_at }).catch(() => {}),
    );
  }

  return (
    <div className={reducedMotion() ? "recap-screen calm" : "recap-screen"} data-testid="story-screen">
      {data.loading && !data.data && <Loading />}
      {data.error && <ErrorBox text={errorText(data.error)} />}
      {data.data && !person && (
        <div className="recap-end">
          <p className="recap-big">새 기록이 없어요</p>
          <button className="btn pop wide" onClick={() => void close()}>피드로</button>
        </div>
      )}
      {person && (
        <StoryPlayer key={person.handle} items={person.items} prefix="story" onClose={() => void close()}
          onDone={() => move(1)} onBackAtStart={() => { if (at > 0) move(-1); }} onSwipe={move}
          onShow={(it) => seen(it as StoryEntry)}
          top={(it) => (
            <div className="story-who">
              <Avatar name={person.display_name} url={person.avatar_url} size="sm" />
              <b data-testid="story-owner">{person.display_name}</b>
              <span className="story-time">{relativeTime((it as StoryEntry).published_at)}</span>
              <span hidden data-testid="story-owner-handle">{person.handle}</span>
            </div>
          )}
          bottom={(it) => (
            <div className="recap-label story-foot">
              {it.label && <p>{it.label}</p>}
              <Link to={`/u/${enc(person.handle)}/day/${(it as StoryEntry).date}`}
                onPointerDown={(e) => e.stopPropagation()} onPointerUp={(e) => e.stopPropagation()}>
                그날 기록 보기
              </Link>
            </div>
          )} />
      )}
    </div>
  );
}
