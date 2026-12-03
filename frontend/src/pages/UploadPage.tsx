import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { api } from "../api/client";
import { VISIBILITY_LABEL, type AiStatus, type Category, type Photo, type UploadedPhoto, type Visibility } from "../api/types";
import { useMe } from "../auth";
import { Icon } from "../components/Icon";
import { ErrorBox } from "../components/ui";
import { formatDay, kstToday } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";

const MAX_FILES = 5;
const MAX_BYTES = 10 * 1024 * 1024;
const POLL_MS = 1500;
const POLL_TRIES = 20;

type Draft = {
  id: string;
  thumb: string;
  aiStatus: AiStatus;
  ai: Photo["ai"];
  label: string;
  date: string;
  dateSource: string;
  cats: string[];
  visibility: Visibility;
  memo: string;
  editing: boolean; // 이름 입력칸을 열었는가
  aiTouched: boolean; // 사용자가 AI 추천을 받아들였거나 직접 고쳤는가(그 뒤로는 AI 결과로 덮어쓰지 않음)
  done: boolean;
};

export function UploadPage() {
  const me = useMe();
  const nav = useNavigate();
  const [sp] = useSearchParams();
  // 달력에서 날짜를 골라 들어오면 그날로 기록한다(형식이 맞고 오늘까지일 때만). 서버도 미래 날짜는 거부한다.
  const rawDate = sp.get("date") ?? "";
  const presetDate = /^\d{4}-\d{2}-\d{2}$/.test(rawDate) && rawDate <= kstToday() ? rawDate : null;
  const fileInput = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [previews, setPreviews] = useState<string[]>([]);
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [cur, setCur] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const cats = useLoad(() => api.get<{ categories: Category[] }>("/me/categories"), []);
  const uncategorized = cats.data?.categories.find((c) => c.is_system)?.id;

  // 미리보기 URL(blob:)은 화면을 떠날 때 해제
  useEffect(() => () => previews.forEach((u) => URL.revokeObjectURL(u)), [previews]);

  function pick(e: ChangeEvent<HTMLInputElement>) {
    setError("");
    const chosen = [...files, ...Array.from(e.target.files ?? [])];
    e.target.value = "";
    // 화면 검사는 편의용이다. 실제 검증(형식·크기·픽셀 수)은 서버가 한다.
    if (chosen.length > MAX_FILES) return setError(`한 번에 ${MAX_FILES}장까지 올릴 수 있어요.`);
    if (chosen.some((f) => f.size > MAX_BYTES)) return setError("사진은 한 장에 10MB까지 올릴 수 있어요.");
    previews.forEach((u) => URL.revokeObjectURL(u));
    setFiles(chosen);
    setPreviews(chosen.map((f) => URL.createObjectURL(f)));
  }

  async function upload() {
    setBusy(true);
    setError("");
    try {
      const form = new FormData();
      files.forEach((f) => form.append("files", f));
      const r = await api.upload<{ photos: UploadedPhoto[] }>("/photos", form);
      setDrafts(
        r.photos.map((p) => ({
          id: p.id, thumb: p.thumb_url, aiStatus: p.ai_status, ai: null, label: "", date: presetDate ?? p.taken_date,
          dateSource: presetDate ? "manual" : p.date_source, cats: [], visibility: "private", memo: "",
          editing: p.ai_status !== "pending", aiTouched: false, done: false,
        })),
      );
      setCur(0);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  // AI 분석은 업로드 응답 뒤에 서버에서 돈다 → 결과가 나올 때까지 잠깐씩 다시 묻는다.
  const pendingIds = drafts.filter((d) => d.aiStatus === "pending").map((d) => d.id).join(",");
  useEffect(() => {
    if (!pendingIds) return;
    let tries = 0;
    const timer = setInterval(async () => {
      tries++;
      for (const id of pendingIds.split(",")) {
        try {
          const p = await api.get<Photo>(`/photos/${id}`);
          if (p.ai && p.ai.status !== "pending") applyAi(id, p.ai);
        } catch {
          // 다음 차례에 다시
        }
      }
      if (tries >= POLL_TRIES) {
        clearInterval(timer);
        setDrafts((ds) => ds.map((d) => (d.aiStatus === "pending" ? { ...d, aiStatus: "failed", editing: true } : d)));
      }
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [pendingIds]);

  function applyAi(id: string, ai: NonNullable<Photo["ai"]>) {
    setDrafts((ds) =>
      ds.map((d) => {
        if (d.id !== id || d.aiStatus !== "pending") return d;
        const base = { ...d, aiStatus: ai.status, ai };
        if (d.aiTouched) return base;
        // 신뢰도가 낮으면 추천 이름은 칸에 넣어 두되 입력칸을 바로 연다
        return { ...base, label: ai.label ?? "", cats: ai.suggested_category_ids, editing: ai.status !== "done" };
      }),
    );
  }

  const d = drafts[cur];
  const update = (p: Partial<Draft>) => setDrafts((ds) => ds.map((x, i) => (i === cur ? { ...x, ...p } : x)));

  async function confirm() {
    if (!d) return;
    setBusy(true);
    setError("");
    try {
      await api.post(`/photos/${d.id}/confirm`, {
        label: d.label.trim(),
        taken_date: d.date,
        visibility: d.visibility,
        category_ids: d.cats.length ? d.cats : uncategorized ? [uncategorized] : [],
        ...(d.memo.trim() ? { memo: d.memo } : {}),
      });
      const rest = drafts.map((x, i) => (i === cur ? { ...x, done: true } : x));
      setDrafts(rest);
      const nextIdx = rest.findIndex((x) => !x.done);
      if (nextIdx >= 0) setCur(nextIdx);
      else nav(`/u/${encodeURIComponent(me.handle)}/day/${d.date}`, { replace: true });
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  async function close() {
    // 게시하지 않은 초안은 지운다(올린 사진이 서버에 남지 않도록)
    await Promise.allSettled(drafts.filter((x) => !x.done).map((x) => api.del(`/photos/${x.id}`)));
    nav(-1);
  }

  const left = drafts.filter((x) => !x.done).length;
  return (
    <div className="screen bare">
      <div className="bar">
        <button className="icon-btn" aria-label="닫기" onClick={close}><Icon name="x" size={26} /></button>
        <p className="lead grow" style={{ textAlign: "center" }}>새 기록</p>
        <span className="meta" style={{ minWidth: 26, textAlign: "right" }}>{drafts.length ? `${cur + 1}/${drafts.length}` : ""}</span>
      </div>
      <input ref={fileInput} type="file" accept="image/jpeg,image/png,image/webp,image/heic,image/heif" multiple hidden onChange={pick} data-testid="file-input" />

      {!drafts.length ? (
        <>
          {files.length === 0 ? (
            <button className="drop" onClick={() => fileInput.current?.click()} aria-label="사진 고르기">
              <Icon name="camera" size={34} />
              <b>{presetDate ? `${formatDay(presetDate)}의 사진을 골라 주세요` : "오늘의 사진을 골라 주세요"}</b>
              <span className="meta">한 번에 5장, 한 장에 10MB까지</span>
            </button>
          ) : (
            <div className="picker">
              {previews.map((u, i) => <img key={u} src={u} alt={`고른 사진 ${i + 1}`} />)}
              {files.length < MAX_FILES && (
                <button className="add" aria-label="사진 고르기" onClick={() => fileInput.current?.click()}>
                  <Icon name="plus" />더 고르기
                </button>
              )}
            </div>
          )}
          <p className="note" style={{ marginTop: 16 }}><Icon name="lock" size={14} />사진 속 위치정보(GPS)는 저장하기 전에 지워져요</p>
          {error && <ErrorBox text={error} />}
          <button className="btn pop" style={{ marginTop: 24 }} disabled={!files.length || busy} onClick={upload}>
            {busy ? "올리는 중…" : files.length ? `${files.length}장 올리기` : "올리기"}
          </button>
        </>
      ) : d && (
        <>
          <div className="compose-photo">
            <img className="hero-photo" src={d.thumb} alt="올린 사진" />
            <AiFloat d={d}
              onAccept={() => update({ label: d.ai?.label ?? "", cats: d.ai?.suggested_category_ids ?? [], editing: false, aiTouched: true })}
              onEdit={() => update({ editing: true, aiTouched: true })} />
          </div>
          {drafts.length > 1 && (
            <div className="thumb-row">
              {drafts.map((x, i) => (
                <button key={x.id} className={[i === cur ? "on" : "", x.done ? "done" : ""].join(" ")} onClick={() => setCur(i)}
                  aria-label={`${i + 1}번째 사진${x.done ? " (기록함)" : ""}`}>
                  <img src={x.thumb} alt="" />
                </button>
              ))}
            </div>
          )}

          {d.editing && (
            <label className="field">
              <span className="label">무엇을 기록할까요?</span>
              <div className="input">
                <input aria-label="이름" maxLength={50} value={d.label} autoFocus
                  onChange={(e) => update({ label: e.target.value, aiTouched: true })} placeholder="예: 치즈버거" />
              </div>
            </label>
          )}
          {!d.editing && d.label && <p className="title" style={{ marginTop: 20 }}>{d.label}</p>}

          <div className="field">
            <span className="label">카테고리</span>
            <div className="chips" aria-label="카테고리">
              {cats.data?.categories.map((c) => {
                const on = d.cats.includes(c.id);
                const suggested = d.ai?.suggested_category_ids.includes(c.id);
                return (
                  <button key={c.id} className={["chip", on ? "on" : "", suggested ? "ai" : ""].join(" ")} aria-pressed={on}
                    onClick={() => update({ cats: on ? d.cats.filter((x) => x !== c.id) : [...d.cats, c.id].slice(-10), aiTouched: true })}>
                    {suggested && <Icon name="sparkles" size={14} />}{c.name}
                  </button>
                );
              })}
              <NewCategory onCreated={(c) => { cats.setData((x) => x && { categories: [...x.categories, c] }); update({ cats: [...d.cats, c.id] }); }} />
            </div>
          </div>

          <div className="field">
            <span className="label">날짜</span>
            <div className="date-row">
              <div className="grow">
                <div style={{ fontWeight: 700 }}>{formatDay(d.date, true)}</div>
                <div className="meta">{d.dateSource === "exif" ? "사진을 찍은 날" : d.dateSource === "manual" ? "직접 고른 날" : "올린 날"}</div>
              </div>
              <input type="date" aria-label="날짜 바꾸기" value={d.date} max={kstToday()} min="1900-01-01"
                onChange={(e) => e.target.value && update({ date: e.target.value, dateSource: "manual" })} />
            </div>
          </div>

          <label className="field">
            <span className="label">메모 (선택)</span>
            <div className="input"><textarea aria-label="메모" rows={2} maxLength={500} value={d.memo} onChange={(e) => update({ memo: e.target.value })} /></div>
          </label>

          <div className="field">
            <span className="label">누구에게 보일까요?</span>
            <div className="segment" role="radiogroup" aria-label="공개 범위">
              {(["public", "followers", "private"] as const).map((v) => (
                <button key={v} role="radio" aria-checked={d.visibility === v} className={d.visibility === v ? "on" : ""} onClick={() => update({ visibility: v })}>
                  {VISIBILITY_LABEL[v]}
                </button>
              ))}
            </div>
          </div>

          {error && <ErrorBox text={error} />}
          <button className="btn pop" style={{ marginTop: 28 }} disabled={busy || !d.label.trim() || d.done} onClick={confirm}>
            {busy ? "저장하는 중…" : left > 1 ? "기록하고 다음 사진" : "기록하기"}
          </button>
        </>
      )}
    </div>
  );
}

function AiFloat({ d, onAccept, onEdit }: { d: Draft; onAccept: () => void; onEdit: () => void }) {
  const head = <div className="head"><Icon name="sparkles" size={14} />AI 인식</div>;
  if (d.aiStatus === "pending") {
    return <div className="ai-float">{head}<p className="meta" role="status" style={{ margin: "4px 0 0" }}>AI가 사진을 보고 있어요…</p></div>;
  }
  if (d.aiStatus === "done" || d.aiStatus === "low_confidence") {
    const pct = Math.round((d.ai?.confidence ?? 0) * 100);
    return (
      <div className="ai-float">
        {head}
        <p className="guess" data-testid="ai-label">{d.ai?.label}</p>
        <div className="sure"><div className="meter"><i style={{ width: `${pct}%` }} /></div>신뢰도 {pct}%</div>
        {d.aiStatus === "low_confidence" && <p className="meta" style={{ margin: "6px 0 0" }}>확실하지 않아요. 이름을 확인해 주세요.</p>}
        <div className="chips">
          <button className="chip on" onClick={onAccept}><Icon name="check" size={14} />맞아요</button>
          <button className="chip" onClick={onEdit}>직접 고칠래요</button>
        </div>
      </div>
    );
  }
  const text = d.aiStatus === "failed" ? "AI가 이 사진은 알아보지 못했어요. 이름을 직접 적어 주세요." : "AI 인식이 꺼져 있어요. 이름을 직접 적어 주세요.";
  return <div className="ai-float">{head}<p className="meta" style={{ margin: "4px 0 0" }} data-testid={d.aiStatus === "disabled" ? "ai-disabled" : undefined}>{text}</p></div>;
}

function NewCategory({ onCreated }: { onCreated: (c: Category) => void }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  if (!open) return <button className="chip" onClick={() => setOpen(true)}><Icon name="plus" size={14} />새 카테고리</button>;
  return (
    <form className="row" style={{ width: "100%" }} onSubmit={async (e) => {
      e.preventDefault();
      setError("");
      try {
        onCreated(await api.post<Category>("/me/categories", { name }));
        setName("");
        setOpen(false);
      } catch (err) {
        setError(errorText(err));
      }
    }}>
      <div className="input grow" style={{ minHeight: 44 }}><input aria-label="새 카테고리 이름" maxLength={20} value={name} onChange={(e) => setName(e.target.value)} required autoFocus /></div>
      <button className="pill">추가</button>
      {error && <span className="error">{error}</span>}
    </form>
  );
}
