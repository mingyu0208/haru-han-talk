import { useState, type FormEvent } from "react";
import { api, ApiError } from "../api/client";
import { VISIBILITY_LABEL, type Category, type DayPhoto, type Visibility } from "../api/types";
import { kstToday } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";

type Props = {
  photo: DayPhoto;
  date: string; // 지금 보고 있는 날짜(= 사진 날짜)
  onCancel: () => void;
  onSaved: (newDate: string) => void;
};

/** 내 기록 고치기. 바뀐 값만 보낸다(공개 범위를 건드리지 않으면 숨김 상태도 그대로). */
export function PhotoEditForm({ photo, date, onCancel, onSaved }: Props) {
  const cats = useLoad(() => api.get<{ categories: Category[] }>("/me/categories"), []);
  const [label, setLabel] = useState(photo.label ?? "");
  const [picked, setPicked] = useState<string[]>(photo.categories.map((c) => c.id));
  const [day, setDay] = useState(date);
  const [memo, setMemo] = useState(photo.memo ?? "");
  const [vis, setVis] = useState<Visibility | null>(null); // null = 그대로
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const shownVis = vis ?? photo.visibility;
  const sameCats = picked.length === photo.categories.length && photo.categories.every((c) => picked.includes(c.id));

  async function save(e: FormEvent) {
    e.preventDefault();
    const body: Record<string, unknown> = {};
    if (label.trim() !== (photo.label ?? "")) body.label = label.trim();
    if (memo !== (photo.memo ?? "")) body.memo = memo;
    if (day !== date) body.taken_date = day;
    if (vis && (vis !== photo.visibility || photo.hidden)) body.visibility = vis;
    if (!sameCats) body.category_ids = picked;
    if (!Object.keys(body).length) return onCancel();
    setBusy(true);
    setError("");
    try {
      await api.patch(`/photos/${photo.id}`, body);
      onSaved(day);
    } catch (err) {
      setError(err instanceof ApiError && err.status === 422 ? "입력한 값을 확인해 주세요. 이름은 1~50자, 메모는 500자까지예요." : errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="edit-form" onSubmit={save} aria-label="기록 수정">
      <label className="field">
        <span className="label">이름</span>
        <div className="input"><input aria-label="이름" maxLength={50} value={label} onChange={(e) => setLabel(e.target.value)} required /></div>
      </label>

      <div className="field">
        <span className="label">카테고리</span>
        <div className="chips" aria-label="카테고리">
          {cats.data?.categories.map((c) => {
            const on = picked.includes(c.id);
            return (
              <button type="button" key={c.id} className={on ? "chip on" : "chip"} aria-pressed={on}
                onClick={() => setPicked(on ? picked.filter((x) => x !== c.id) : [...picked, c.id].slice(-10))}>
                {c.name}
              </button>
            );
          })}
        </div>
      </div>

      <label className="field">
        <span className="label">날짜</span>
        <div className="input">
          <input type="date" aria-label="날짜" value={day} min="1900-01-01" max={kstToday()}
            onChange={(e) => e.target.value && setDay(e.target.value)} required />
        </div>
      </label>

      <label className="field">
        <span className="label">메모</span>
        <div className="input"><textarea aria-label="메모" rows={3} maxLength={500} value={memo} onChange={(e) => setMemo(e.target.value)} /></div>
      </label>

      <div className="field">
        <span className="label">누구에게 보일까요?</span>
        <div className="segment" role="radiogroup" aria-label="공개 범위">
          {(["public", "followers", "private"] as const).map((v) => (
            <button type="button" key={v} role="radio" aria-checked={shownVis === v} className={shownVis === v ? "on" : ""} onClick={() => setVis(v)}>
              {VISIBILITY_LABEL[v]}
            </button>
          ))}
        </div>
        {photo.hidden && !vis && <p className="meta" style={{ margin: "8px 0 0" }}>지금은 숨겨 둔 상태예요. 공개 범위를 고르면 숨김이 풀려요.</p>}
      </div>

      {error && <p className="error" role="alert">{error}</p>}
      <div className="row" style={{ marginTop: 20 }}>
        <button type="button" className="btn ghost" onClick={onCancel} disabled={busy}>취소</button>
        <button className="btn pop" disabled={busy || !label.trim() || picked.length === 0}>{busy ? "저장하는 중…" : "저장"}</button>
      </div>
      {picked.length === 0 && <p className="meta">카테고리를 하나 이상 골라 주세요.</p>}
    </form>
  );
}
