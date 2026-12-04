import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { api } from "../api/client";
import type { Me } from "../api/types";
import { useAuth, useMe } from "../auth";
import { Icon } from "../components/Icon";
import { Avatar, BackBar, ErrorBox } from "../components/ui";
import { errorText } from "../lib/hooks";
import { deviceSubscribed, disablePush, enablePush } from "../lib/push";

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
  // 스위치는 '이 기기가 실제로 받는 중인지'로 보여 준다(계정 설정만 켜져 있고 이 기기 구독이 없을 수 있음)
  const [remind, setRemind] = useState(false);
  useEffect(() => {
    if (me.reminders_enabled) deviceSubscribed().then(setRemind, () => setRemind(false));
  }, [me.reminders_enabled]);
  const [remindMsg, setRemindMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [bye, setBye] = useState(false);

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

  async function toggleRemind(on: boolean) {
    setRemindMsg("");
    setBusy(true);
    try {
      if (on) {
        const r = await enablePush();
        if (r !== "ok") {
          setRemindMsg(
            r === "denied" ? "브라우저에서 알림이 막혀 있어요. 사이트 설정에서 알림을 허용해 주세요."
              : r === "disabled" ? "지금은 서버에서 알림 기능이 꺼져 있어요."
                : "이 브라우저는 알림을 받을 수 없어요. 아이폰은 홈 화면에 추가한 뒤에 켤 수 있어요.",
          );
          return;
        }
      } else {
        await disablePush();
      }
      setMe(await api.patch<Me>("/me", { reminders_enabled: on }));
      setRemind(on);
    } catch (e) {
      setRemindMsg(errorText(e));
    } finally {
      setBusy(false);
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

        <label className="check-row">
          <input type="checkbox" checked={remind} disabled={busy} onChange={(e) => toggleRemind(e.target.checked)} />
          <span className="check" aria-hidden><Icon name="check" size={16} /></span>
          <span className="grow">
            <b>저녁 기록 알림</b>
            <small className="meta">그날 기록이 없으면 저녁 9시와 11시에 알려 드려요. 아이폰은 홈 화면에 추가한 뒤에 알림을 받을 수 있어요.</small>
          </span>
        </label>
        {remindMsg && <p className="meta" role="status">{remindMsg}</p>}

        {err && <ErrorBox text={err} />}
        <div className="row dp-actions">
          <button className="btn ghost" onClick={() => nav(-1)}>취소</button>
          <button className="btn" disabled={busy || !name.trim() || bioLines > 5} onClick={save}>저장</button>
        </div>

        <div className="danger-zone">
          <button className="btn danger-ghost wide" onClick={() => setBye(true)}>계정 삭제</button>
        </div>
      </div>
      {bye && <WithdrawDialog onClose={() => setBye(false)} />}
    </div>
  );
}

/** 계정 삭제 확인(브라우저 경고창 대신 화면 안 상자). 비밀번호, 소셜 전용 계정은 아이디로 본인 확인. */
function WithdrawDialog({ onClose }: { onClose: () => void }) {
  const me = useMe();
  const nav = useNavigate();
  const [value, setValue] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const label = me.has_password ? "비밀번호" : "아이디";

  async function go() {
    setBusy(true);
    setErr("");
    try {
      await api.delJson("/me", me.has_password ? { password: value } : { handle: value.trim() });
      await disablePush().catch(() => {});
      window.dispatchEvent(new Event("haru:auth-lost"));
      nav("/login", { replace: true });
    } catch (e) {
      setErr(errorText(e));
      setBusy(false);
    }
  }

  return (
    <div className="room-dialog-back" onClick={onClose}>
      <div className="room-dialog" role="dialog" aria-modal="true" aria-labelledby="bye-title" onClick={(e) => e.stopPropagation()}>
        <p id="bye-title" className="lead">계정을 삭제할까요?</p>
        <p className="meta">모든 기록과 사진이 지워져요. 댓글·좋아요·팔로우·방도 함께 지워지고 되돌릴 수 없어요.</p>
        <label className="field">
          <span className="label">{me.has_password ? "비밀번호를 입력해 주세요" : `아이디(${me.handle})를 입력해 주세요`}</span>
          <div className="input">
            <input aria-label={label} type={me.has_password ? "password" : "text"} autoComplete={me.has_password ? "current-password" : "off"}
              value={value} maxLength={256} onChange={(e) => setValue(e.target.value)} />
          </div>
        </label>
        {err && <p className="error" role="alert">{err}</p>}
        <button className="btn danger wide" disabled={busy || !value} onClick={go}>{busy ? "삭제하는 중…" : "삭제하기"}</button>
        <button className="btn ghost wide" disabled={busy} onClick={onClose}>취소</button>
      </div>
    </div>
  );
}
