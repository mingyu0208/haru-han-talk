import { useState } from "react";
import { Link } from "react-router";
import { api } from "../api/client";
import type { FeedPost, Page } from "../api/types";
import { StoryPlayer } from "../components/StoryPlayer";
import { ErrorBox, Loading } from "../components/ui";
import { shortDay } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";
import { feedAdvance } from "../lib/stories";
import { reducedMotion } from "../lib/streak";

const enc = encodeURIComponent;
type FeedPage_ = Page<"posts", FeedPost>;

/**
 * 피드: 들어오면 바로 전체 공개 기록이 화면 가득. 한 묶음(한 사람의 하루)을 다 보면 다음 묶음,
 * 옆으로 쓸면 다음·이전 묶음, 끝에 닿으면 다음 쪽을 불러온다. 탭 화면이라 닫기는 없다.
 */
export function FeedPage() {
  const first = useLoad(() => api.get<FeedPage_>("/feed/public"), []);
  const [extra, setExtra] = useState<FeedPost[]>([]);
  const [cursor, setCursor] = useState<string | null | undefined>(undefined);
  const [at, setAt] = useState(0);
  const [loading, setLoading] = useState(false);
  const next = cursor === undefined ? first.data?.next_cursor ?? null : cursor;
  const posts = [...(first.data?.posts ?? []), ...extra];
  const post = posts[Math.min(at, posts.length - 1)];

  async function move(dir: 1 | -1) {
    const r = feedAdvance(at, posts.length, !!next, dir);
    if (!r) return;
    if ("to" in r) { setAt(r.to); return; }
    if (loading || !next) return;
    setLoading(true);
    try {
      const page = await api.get<FeedPage_>(`/feed/public?cursor=${enc(next)}`);
      setExtra((x) => [...x, ...page.posts]);
      setCursor(page.next_cursor);
      if (page.posts.length) setAt(posts.length);
    } catch {
      /* 다음 쪽을 못 받으면 그 자리에 머문다 */
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className={reducedMotion() ? "recap-screen feed-screen calm" : "recap-screen feed-screen"}>
      {first.loading && <Loading />}
      {first.error && <ErrorBox text={errorText(first.error)} onRetry={first.reload} />}
      {first.data && !posts.length && (
        <div className="recap-end"><p className="recap-big">아직 전체 공개된 기록이 없어요</p></div>
      )}
      {post && (
        <StoryPlayer key={`${post.owner.handle}/${post.taken_date}`} items={post.photos} prefix="feed"
          onDone={() => void move(1)} onBackAtStart={() => void move(-1)} onSwipe={(d) => void move(d)}
          top={() => (
            <div className="story-who">
              <Link to={`/u/${enc(post.owner.handle)}`} data-testid="feed-owner" className="feed-owner"
                onPointerDown={(e) => e.stopPropagation()} onPointerUp={(e) => e.stopPropagation()}>
                <b>{post.owner.display_name}</b>
              </Link>
              <span className="story-time">{shortDay(post.taken_date)}</span>
            </div>
          )}
          bottom={(it) => (
            <div className="recap-label story-foot">
              {it.label && <p>{it.label}</p>}
              <Link to={`/u/${enc(post.owner.handle)}/day/${post.taken_date}`}
                onPointerDown={(e) => e.stopPropagation()} onPointerUp={(e) => e.stopPropagation()}>
                그날 기록 보기
              </Link>
            </div>
          )} />
      )}
    </div>
  );
}
