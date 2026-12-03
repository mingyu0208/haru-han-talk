import { useRef, useState } from "react";
import { useNavigate } from "react-router";
import { api } from "../api/client";
import type { Me } from "../api/types";
import { useAuth, useMe } from "../auth";
import { Icon } from "../components/Icon";
import { Avatar, BackBar, ErrorBox } from "../components/ui";
import { errorText } from "../lib/hooks";

const BIO_MAX = 150;

/** 내 프로필 꾸미기: 사진, 이름, 소개, 비공개 계정. 아이디(@handle)는 바꿀 수 없다. */
export function ProfileEditPage() {
  const me = useMe();
  const { setMe } = useAuth();
  const nav = useNavigate();
  const file = useRef<HTMLInputElement>(null);
  const [name, setName] = useState(me.display_name);
  const [bio, setBio] = useState(me.bio);
  const [priv, setPriv] = useState(me.is_private);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function photo(f: File | undefined) {
    if (!f) return;
    setErr("");
    setBusy(true);
    try {
      const form = new FormData();
      form.append("file", f);
      setMe(await api.uploadPut<Me>("/me/avatar", form));
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
      if (file.current) file.current.value = "";
    }
  }

  async function removePhoto() {
    setErr("");
    try {
      setMe(await api.del<Me>("/me/avatar"));
    } catch (e) {
      setErr(errorText(e));
    }
  }

  async function save() {
    setErr("");
    const body: Partial<Pick<Me, "display_name" | "bio" | "is_private">> = {};
    if (name.trim() !== me.display_name) body.display_name = name;
    if (bio.trim() !== me.bio) body.bio = bio;
    if (priv !== me.is_private) body.is_private = priv;
    setBusy(true);
    try {
      if (Object.keys(body).length) setMe(await api.patch<Me>("/me", body));
      nav("/me", { replace: true });
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  const bioLines = bio.split("\n").length;
  return (
    <div className="screen">
      <BackBar><p className="lead">프로필 편집</p></BackBar>

      <div className="avatar-edit">
        <Avatar name={name || me.display_name} url={me.avatar_url} size="xl" />
        <div className="row">
          <button className="pill soft" disabled={busy} onClick={() => file.current?.click()}>사진 바꾸기</button>
          {me.avatar_url && <button className="pill quiet" disabled={busy} onClick={removePhoto}>사진 지우기</button>}
        </div>
        <input ref={file} type="file" accept="image/jpeg,image/png,image/webp,image/heic" hidden aria-label="프로필 사진 고르기"
          onChange={(e) => photo(e.target.files?.[0])} />
      </div>

      <div className="edit-form">
        <label className="field">
          <span className="label">이름</span>
          <div className="input"><input aria-label="이름" value={name} maxLength={20} onChange={(e) => setName(e.target.value)} /></div>
        </label>
        <label className="field">
          <span className="label">소개</span>
          <div className="input"><textarea aria-label="소개" value={bio} rows={3} maxLength={BIO_MAX} placeholder="나를 한두 줄로 소개해 보세요"
            onChange={(e) => setBio(e.target.value)} /></div>
          <small className="meta counter">{bio.length}/{BIO_MAX}{bioLines > 5 && " · 다섯 줄까지 쓸 수 있어요"}</small>
        </label>

        <label className="check-row">
          <input type="checkbox" checked={priv} onChange={(e) => setPriv(e.target.checked)} />
          <span className="check" aria-hidden><Icon name="check" size={16} /></span>
          <span className="grow">
            <b>비공개 계정</b>
            <small className="meta">켜면 내가 수락한 팔로워만 기록을 볼 수 있어요. 전체 공개로 올린 기록도 피드에 나오지 않아요.</small>
          </span>
        </label>

        {err && <ErrorBox text={err} />}
        <div className="row dp-actions">
          <button className="btn ghost" onClick={() => nav(-1)}>취소</button>
          <button className="btn" disabled={busy || !name.trim() || bioLines > 5} onClick={save}>저장</button>
        </div>
      </div>
    </div>
  );
}
