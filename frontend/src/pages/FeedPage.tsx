import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { api } from "../api/client";
import type { FeedPost, Page, Stories, StoryScope } from "../api/types";
import { Icon } from "../components/Icon";
import { Avatar, ErrorBox, Loading, MeButton } from "../components/ui";
import { shortDay } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";

const enc = encodeURIComponent;

export function FeedPage() {
  const first = useLoad(() => api.get<Page<"posts", FeedPost>>("/feed/public"), []);
  const [extra, setExtra] = useState<FeedPost[]>([]);
  const [cursor, setCursor] = useState<string | null | undefined>(undefined);
  const next = cursor === undefined ? first.data?.next_cursor : cursor;
  const posts = [...(first.data?.posts ?? []), ...extra];

  async function more() {
    if (!next) return;
    const r = await api.get<Page<"posts", FeedPost>>(`/feed/public?cursor=${enc(next)}`);
    setExtra((x) => [...x, ...r.posts]);
    setCursor(r.next_cursor);
  }

  return (
    <div className="screen">
      <div className="bar"><h1 className="display grow">피드</h1><MeButton /></div>
      <StoryRow />
      <p className="meta" style={{ marginBottom: 20 }}>모두에게 공개된 기록이에요.</p>
      {first.loading && <Loading />}
      {first.error && <ErrorBox text={errorText(first.error)} />}
      {first.data && !posts.length && <p className="empty">아직 전체 공개된 기록이 없어요.</p>}
      {posts.map((p) => <Post key={`${p.owner.handle}/${p.taken_date}`} p={p} />)}
      {next && <button className="link" onClick={more}>더 보기</button>}
    </div>
  );
}

/** 최근 24시간 동안 올린 사람들(안 본 사람 먼저). 누르면 스토리로 넘겨 본다 */
function StoryRow() {
  const [params, setParams] = useSearchParams();
  const scope: StoryScope = params.get("scope") === "following" ? "following" : "all";
  const data = useLoad(() => api.get<Stories>(`/feed/stories?scope=${scope}`), [scope]);
  const people = data.data?.people ?? [];
  function pick(s: StoryScope) {
    setParams(s === "following" ? { scope: s } : {}, { replace: true });
  }
  return (
    <section className="stories" aria-label="스토리">
      <div className="segment small" role="radiogroup" aria-label="스토리 범위">
        {(["all", "following"] as const).map((s) => (
          <button key={s} role="radio" aria-checked={scope === s} className={scope === s ? "on" : ""} onClick={() => pick(s)}>
            {s === "all" ? "전체" : "팔로우만"}
          </button>
        ))}
      </div>
      {data.error && <ErrorBox text={errorText(data.error)} />}
      {data.data && !people.length && (
        <p className="meta story-empty">
          {scope === "following" ? "팔로우한 사람의 새 기록이 없어요" : "최근 24시간 동안 새 기록이 없어요"}
        </p>
      )}
      {people.length > 0 && (
        <div className="story-row" data-testid="story-row">
          {people.map((p) => (
            <Link key={p.handle} to={`/stories?scope=${scope}&start=${enc(p.handle)}`} data-testid={`story-${p.handle}`}
              className={p.seen ? "story-dot seen" : "story-dot"}
              aria-label={`${p.display_name}님 스토리${p.seen ? ", 봤음" : ""}`}>
              <span className="story-ring"><Avatar name={p.display_name} url={p.avatar_url} /></span>
              <span className="story-name">{p.display_name}</span>
            </Link>
          ))}
        </div>
      )}
    </section>
  );
}

function Post({ p }: { p: FeedPost }) {
  const [i, setI] = useState(0);
  const day = `/u/${enc(p.owner.handle)}/day/${p.taken_date}`;
  const many = p.photos.length > 1;
  const cur = p.photos[Math.min(i, p.photos.length - 1)];
  return (
    <article className="post" data-testid="feed-post">
      <Link to={`/u/${enc(p.owner.handle)}`} className="who">
        <Avatar name={p.owner.display_name} size="sm" />
        <div className="grow"><b>{p.owner.display_name}</b></div>
        <span className="meta">{shortDay(p.taken_date)}</span>
      </Link>
      {/* 친구가 아니면 날짜 상세에서 보기만 가능(좋아요·댓글은 서버가 거부) */}
      <div className="slide-wrap">
        <div className="slides" aria-label={many ? `사진 ${p.photos.length}장, 옆으로 넘겨 보기` : undefined}
          onScroll={(e) => { const el = e.currentTarget; setI(Math.round(el.scrollLeft / (el.clientWidth + 8))); }}>
          {p.photos.map((ph, n) => (
            <Link key={ph.id} to={day} aria-label={many ? `${n + 1}번째 사진 ${ph.label ?? ""}`.trim() : undefined}>
              <img className="hero-photo" src={ph.thumb_url} alt={ph.label ?? "사진"} loading="lazy" />
              {ph.media_type === "video" && <span className="play-badge big" aria-label="영상, 눌러서 보기"><Icon name="play" size={22} /></span>}
            </Link>
          ))}
        </div>
        {many && <span className="slide-count" data-testid="slide-count">{i + 1}/{p.count}</span>}
      </div>
      {many && (
        <div className="dots" aria-hidden>
          {p.photos.map((ph, n) => <span key={ph.id} className={n === i ? "on" : ""} />)}
        </div>
      )}
      {cur.label && <Link to={day}><p className="cap">{cur.label}</p></Link>}
    </article>
  );
}
