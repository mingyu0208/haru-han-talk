import { useState } from "react";
import { Link } from "react-router";
import { api } from "../api/client";
import type { FeedPost, Page } from "../api/types";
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
      <p className="meta" style={{ marginTop: -8, marginBottom: 20 }}>모두에게 공개된 기록이에요.</p>
      {first.loading && <Loading />}
      {first.error && <ErrorBox text={errorText(first.error)} />}
      {first.data && !posts.length && <p className="empty">아직 전체 공개된 기록이 없어요.</p>}
      {posts.map((p) => <Post key={`${p.owner.handle}/${p.taken_date}`} p={p} />)}
      {next && <button className="link" onClick={more}>더 보기</button>}
    </div>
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
