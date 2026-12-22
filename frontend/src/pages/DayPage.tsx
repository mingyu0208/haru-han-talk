import { useEffect, useState, type FormEvent, type UIEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, ApiError } from "../api/client";
import { VISIBILITY_LABEL, type Comment, type DayPhoto, type Page, type Photo, type Profile } from "../api/types";
import { useMe } from "../auth";
import { Icon } from "../components/Icon";
import { PhotoEditForm } from "../components/PhotoEditForm";
import { Avatar, BackBar, ErrorBox, Loading, MoreButton } from "../components/ui";
import { formatDay, kstToday, relativeTime } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";

const enc = encodeURIComponent;

export function DayPage() {
  const me = useMe();
  const nav = useNavigate();
  const { handle = "", date = "" } = useParams();
  const mine = handle === me.handle;
  const day = useLoad(() => api.get<{ photos: DayPhoto[] }>(`/users/${enc(handle)}/days/${enc(date)}`), [handle, date]);
  const profile = useLoad(() => (mine ? Promise.resolve(null) : api.get<Profile>(`/users/${enc(handle)}`)), [handle, mine]);
  const [sel, setSel] = useState(0);

  // 좋아요·댓글은 본인과 친구(내 팔로우를 수락한 사람)만. 서버도 403으로 막는다(화면은 안내만).
  const canInteract = mine || profile.data?.relation.i_follow === "accepted";
  const photos = day.data?.photos ?? [];
  const idx = Math.min(sel, Math.max(0, photos.length - 1));
  const photo = photos[idx];

  function patch(id: string, p: Partial<DayPhoto>) {
    day.setData((d) => d && { photos: d.photos.map((x) => (x.id === id ? { ...x, ...p } : x)) });
  }

  function onScroll(e: UIEvent<HTMLDivElement>) {
    const el = e.currentTarget;
    const w = (el.firstElementChild as HTMLElement | null)?.offsetWidth ?? el.clientWidth;
    setSel(Math.round(el.scrollLeft / (w + 8)));
  }

  const validDate = /^\d{4}-\d{2}-\d{2}$/.test(date);
  // 내 날짜이고 오늘까지면 그날 기록을 바로 올릴 수 있다(날짜는 업로드 화면에서 이날로 맞춰짐)
  const canAdd = mine && validDate && date <= kstToday();
  const addTo = `/upload?date=${date}`;
  const ownerName = mine ? me.display_name : profile.data?.display_name ?? handle;
  return (
    <div className="screen bare">
      <BackBar right={
        <>
          {canAdd && photos.length > 0 && (
            <Link className="icon-btn" to={addTo} aria-label="이날 사진 더 올리기"><Icon name="plus" size={24} /></Link>
          )}
          {/* 이 기록 주인의 프로필로 */}
          <Link className="icon-btn" to={mine ? "/me" : `/u/${enc(handle)}`} aria-label={`${ownerName}님 프로필`} data-testid="owner-profile">
            <Avatar name={ownerName} url={mine ? me.avatar_url : profile.data?.avatar_url} size="sm" />
          </Link>
        </>
      }>
        <p className="lead">{validDate ? formatDay(date) : date}</p>
        {!mine && profile.data && <p className="meta" style={{ margin: 0 }}>{profile.data.display_name}님의 기록</p>}
      </BackBar>
      {day.loading && !day.data && <Loading />}
      {day.error && <ErrorBox text={errorText(day.error)} onRetry={day.reload} />}
      {day.data && !photos.length && (
        canAdd ? (
          <div className="empty-day">
            <p className="empty">이날은 아직 기록이 없어요.</p>
            <Link className="btn pop" to={addTo}><Icon name="plus" size={20} />이날 기록 올리기</Link>
          </div>
        ) : <p className="empty">이날 볼 수 있는 기록이 없어요.</p>
      )}

      {photo && (
        <>
          <div className={photos.length > 1 ? "hero-strip multi" : "hero-strip"} onScroll={onScroll}>
            {photos.map((p, i) => p.media_type === "video" && p.video_url ? (
              // 영상: 재생 조작이 버튼 안에 있으면 안 되므로 div. 소리는 사용자가 켠다
              <div key={p.id} className="hero-item" aria-current={i === idx} onClick={() => setSel(i)}>
                <video className="hero-photo" src={p.video_url} poster={p.image_url} controls playsInline preload="metadata"
                  aria-label={`${i + 1}번째 영상 ${p.label ?? ""}`.trim()} data-testid="day-video" />
              </div>
            ) : (
              <button key={p.id} onClick={() => setSel(i)} aria-label={`${i + 1}번째 사진`} aria-current={i === idx}>
                <img className="hero-photo" src={p.image_url} alt={p.label ?? "사진"} />
              </button>
            ))}
          </div>
          {photos.length > 1 && (
            <div className="dots-nav" aria-hidden="true">{photos.map((p, i) => <i key={p.id} className={i === idx ? "on" : ""} />)}</div>
          )}
          <PhotoInfo key={photo.id} photo={photo} mine={mine} canInteract={canInteract} onChange={(p) => patch(photo.id, p)}
            onDeleted={() => { setSel(0); day.reload(); }} date={date}
            onEdited={(d) => (d === date ? day.reload() : nav(`/u/${enc(handle)}/day/${d}`, { replace: true }))} />
          <Comments key={`c-${photo.id}`} photo={photo} mine={mine} canInteract={canInteract} me={me.handle}
            onCount={(n) => patch(photo.id, { comment_count: n })} />
        </>
      )}
    </div>
  );
}

function PhotoInfo({ photo, mine, canInteract, onChange, onDeleted, date, onEdited }: {
  photo: DayPhoto; mine: boolean; canInteract: boolean; onChange: (p: Partial<DayPhoto>) => void; onDeleted: () => void;
  date: string; onEdited: (newDate: string) => void;
}) {
  const [msg, setMsg] = useState("");
  const [confirmDel, setConfirmDel] = useState(false);
  const [editing, setEditing] = useState(false);
  const detail = useLoad(() => (mine ? api.get<Photo>(`/photos/${photo.id}`) : Promise.resolve(null)), [photo.id, mine]);
  const ai = detail.data?.ai;

  async function toggleLike() {
    setMsg("");
    try {
      const path = `/photos/${photo.id}/like`;
      const r = await (photo.liked_by_me ? api.del<{ liked: boolean; like_count: number }>(path) : api.put<{ liked: boolean; like_count: number }>(path));
      onChange({ liked_by_me: r.liked, like_count: r.like_count });
    } catch (e) {
      setMsg(errorText(e));
    }
  }

  async function toggleHide() {
    setMsg("");
    try {
      const r = await api.post<Photo>(`/photos/${photo.id}/${photo.hidden ? "unhide" : "hide"}`);
      onChange({ visibility: r.visibility, hidden: r.hidden });
    } catch (e) {
      setMsg(errorText(e));
    }
  }

  async function remove() {
    try {
      await api.del(`/photos/${photo.id}`);
      onDeleted();
    } catch (e) {
      setMsg(errorText(e));
    }
  }

  if (editing) {
    return (
      <div className="photo-head">
        <PhotoEditForm photo={photo} date={date} onCancel={() => setEditing(false)}
          onSaved={(d) => { setEditing(false); onEdited(d); }} />
      </div>
    );
  }

  return (
    <div className="photo-head">
      <h1 className="title" data-testid="photo-label">{photo.label ?? "이름 없는 기록"}</h1>
      {ai && ai.label && (ai.status === "done" || ai.status === "low_confidence") && (
        <div className="ai-line">
          <Icon name="sparkles" size={15} />AI가 본 것: {ai.label}{ai.confidence != null && ` ${Math.round(ai.confidence * 100)}%`}
        </div>
      )}
      <div className="row" style={{ flexWrap: "wrap", gap: 14, marginTop: 10 }}>
        {photo.categories.map((c) => <span key={c.id} className="tag">#{c.name}</span>)}
        <span className="tag" data-testid="visibility"><Icon name={photo.visibility === "private" ? "lock" : photo.visibility === "public" ? "globe" : "users"} size={14} />{VISIBILITY_LABEL[photo.visibility]}</span>
      </div>
      {photo.memo && <p className="memo">{photo.memo}</p>}
      <div className="actions">
        <button onClick={toggleLike} aria-pressed={photo.liked_by_me} aria-label="좋아요" className={photo.liked_by_me ? "liked" : ""}
          disabled={!canInteract}>
          <Icon name="heart" size={22} filled={photo.liked_by_me} /><span data-testid="like-count">{photo.like_count}</span>
        </button>
        <span className="row" style={{ fontWeight: 700 }}><Icon name="message" size={22} />{photo.comment_count}</span>
        <span className="grow" />
        {mine && (
          <>
            <button onClick={() => setEditing(true)} className="quiet"><Icon name="pencil" size={18} />수정</button>
            {(photo.hidden || photo.visibility !== "private") && (
              <button onClick={toggleHide} className="quiet">
                <Icon name={photo.hidden ? "eye" : "eye-off"} size={18} />{photo.hidden ? "다시 보이기" : "숨기기"}
              </button>
            )}
            <button onClick={() => setConfirmDel(true)} className="quiet" aria-label="삭제"><Icon name="trash" size={18} /></button>
          </>
        )}
      </div>
      {confirmDel && (
        <div className="sheet" style={{ marginTop: 12 }}>
          <p style={{ margin: "0 0 12px" }}>이 사진을 지울까요? 지우면 되돌릴 수 없어요.</p>
          <div className="row">
            <button className="pill warn" onClick={remove}>지우기</button>
            <button className="pill soft" onClick={() => setConfirmDel(false)}>그대로 두기</button>
          </div>
        </div>
      )}
      {!canInteract && <p className="note" style={{ marginTop: 12 }}><Icon name="lock" size={14} />좋아요와 댓글은 친구만 남길 수 있어요</p>}
      {msg && <p className="error" role="alert">{msg}</p>}
    </div>
  );
}

function Comments({ photo, mine, canInteract, me, onCount }: {
  photo: DayPhoto; mine: boolean; canInteract: boolean; me: string; onCount: (n: number) => void;
}) {
  const [list, setList] = useState<Comment[]>([]);
  const [next, setNext] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false); // 두 번 눌러 같은 댓글이 두 개 달리지 않게
  const [error, setError] = useState("");

  useEffect(() => {
    api.get<Page<"comments", Comment>>(`/photos/${photo.id}/comments`).then(
      (r) => { setList(r.comments); setNext(r.next_cursor); },
      (e) => setError(errorText(e)),
    );
  }, [photo.id]);

  async function more() {
    if (!next) return;
    const r = await api.get<Page<"comments", Comment>>(`/photos/${photo.id}/comments?cursor=${enc(next)}`);
    setList((l) => [...l, ...r.comments]);
    setNext(r.next_cursor);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const c = await api.post<Comment>(`/photos/${photo.id}/comments`, { body: text });
      setList((l) => [...l, c]);
      setText("");
      onCount(photo.comment_count + 1);
    } catch (err) {
      setError(err instanceof ApiError && err.status === 422 ? "댓글은 1~300자로 써 주세요." : errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    try {
      await api.del(`/comments/${id}`);
      setList((l) => l.map((c) => (c.id === id ? { ...c, deleted: true, body: null } : c)));
      onCount(Math.max(0, photo.comment_count - 1));
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <section aria-label="댓글" style={{ marginTop: 8 }}>
      {list.length === 0 && !error && <p className="empty">{canInteract ? "첫 댓글을 남겨 보세요." : "아직 댓글이 없어요."}</p>}
      {list.map((c) => (
        <div key={c.id} className="comment" data-testid="comment">
          <Avatar name={c.author.display_name} url={c.author.avatar_url} size="sm" />
          <div className="grow">
            <div className="row" style={{ gap: 6 }}>
              <b style={{ fontSize: 14 }}>{c.author.display_name}</b>
              <span className="meta">{relativeTime(c.created_at)}</span>
            </div>
            {/* 댓글 원문은 반드시 텍스트로 출력한다(React가 이스케이프). innerHTML 계열은 쓰지 않는다. */}
            <div className="body">{c.deleted ? <span className="faint">삭제된 댓글입니다</span> : c.body}</div>
          </div>
          {!c.deleted && (c.author.handle === me || mine) && (
            <button className="icon-btn" aria-label="댓글 삭제" onClick={() => remove(c.id)}><Icon name="x" size={16} /></button>
          )}
        </div>
      ))}
      {next && <MoreButton onMore={more}>댓글 더 보기</MoreButton>}
      {error && <p className="error" role="alert">{error}</p>}
      {canInteract && (
        <form className="composer" onSubmit={submit}>
          <div className="input grow">
            <input aria-label="댓글" placeholder="댓글 남기기 (300자까지)" maxLength={300} value={text} onChange={(e) => setText(e.target.value)} required />
          </div>
          <button className="pill" disabled={busy || !text.trim()}>등록</button>
        </form>
      )}
    </section>
  );
}
