import { useState } from "react";
import { Link } from "react-router";
import { api } from "../api/client";
import type { FeedPhoto, Page } from "../api/types";
import { Avatar, ErrorBox, Loading } from "../components/ui";
import { shortDay } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";

const enc = encodeURIComponent;

export function FeedPage() {
  const first = useLoad(() => api.get<Page<"photos", FeedPhoto>>("/feed/public"), []);
  const [extra, setExtra] = useState<FeedPhoto[]>([]);
  const [cursor, setCursor] = useState<string | null | undefined>(undefined);
  const next = cursor === undefined ? first.data?.next_cursor : cursor;
  const photos = [...(first.data?.photos ?? []), ...extra];

  async function more() {
    if (!next) return;
    const r = await api.get<Page<"photos", FeedPhoto>>(`/feed/public?cursor=${enc(next)}`);
    setExtra((x) => [...x, ...r.photos]);
    setCursor(r.next_cursor);
  }

  return (
    <div className="screen">
      <div className="bar"><h1 className="display">피드</h1></div>
      <p className="meta" style={{ marginTop: -8, marginBottom: 20 }}>모두에게 공개된 기록이에요.</p>
      {first.loading && <Loading />}
      {first.error && <ErrorBox text={errorText(first.error)} />}
      {first.data && !photos.length && <p className="empty">아직 전체 공개된 기록이 없어요.</p>}
      {photos.map((p) => (
        <article key={p.id} className="post" data-testid="feed-post">
          <Link to={`/u/${enc(p.owner.handle)}`} className="who">
            <Avatar name={p.owner.display_name} size="sm" />
            <div className="grow"><b>{p.owner.display_name}</b></div>
            <span className="meta">{shortDay(p.taken_date)}</span>
          </Link>
          {/* 친구가 아니면 날짜 상세에서 보기만 가능(좋아요·댓글은 서버가 403으로 거부) */}
          <Link to={`/u/${enc(p.owner.handle)}/day/${p.taken_date}`}>
            <img className="hero-photo" src={p.thumb_url} alt={p.label ?? "사진"} loading="lazy" />
            {p.label && <p className="cap">{p.label}</p>}
          </Link>
        </article>
      ))}
      {next && <button className="link" onClick={more}>더 보기</button>}
    </div>
  );
}
