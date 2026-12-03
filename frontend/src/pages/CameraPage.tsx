import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { Icon } from "../components/Icon";
import { MAX_ITEMS, MAX_VIDEO_BYTES, MAX_VIDEO_SECONDS, setCaptures } from "../lib/captures";

const HOLD_MS = 300; // 이만큼 누르고 있으면 영상 촬영

type Shot = { file: File; url: string; video: boolean };

/** 브라우저가 녹화할 수 있는 형식. 서버는 MP4·WebM을 받아 MP4로 다시 만든다. */
function recorderType(): { mime: string; ext: string } | null {
  if (typeof MediaRecorder === "undefined") return null;
  for (const [mime, ext] of [
    ["video/mp4", "mp4"], // 사파리(아이폰)
    ["video/webm;codecs=vp9,opus", "webm"],
    ["video/webm;codecs=vp8,opus", "webm"],
    ["video/webm", "webm"],
  ] as const) {
    if (MediaRecorder.isTypeSupported(mime)) return { mime, ext };
  }
  return null;
}

/**
 * 인스타 카메라처럼: 누르면 사진, 꾹 누르면 영상(최대 60초). 찍은 것은 왼쪽 아래에 쌓이고 > 로 올리기 화면.
 * 카메라를 쓸 수 없으면(권한 거부·카메라 없음·https 아님) 앨범에서 고르기로 안내한다.
 */
export function CameraPage() {
  const nav = useNavigate();
  const view = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const rec = useRef<MediaRecorder | null>(null);
  const hold = useRef<number | null>(null);
  const tick = useRef<number | null>(null);
  const [facing, setFacing] = useState<"environment" | "user">("environment");
  const [state, setState] = useState<"starting" | "ready" | "failed">("starting");
  const [hasMic, setHasMic] = useState(false);
  const [recording, setRecording] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [shots, setShots] = useState<Shot[]>([]);
  const [msg, setMsg] = useState("");
  const full = shots.length >= MAX_ITEMS;

  useEffect(() => {
    let cancelled = false;
    async function start() {
      setState("starting");
      stream.current?.getTracks().forEach((t) => t.stop());
      if (!navigator.mediaDevices?.getUserMedia) return setState("failed");
      const video = { facingMode: facing, width: { ideal: 1920 }, height: { ideal: 1080 } };
      let s: MediaStream | null = null;
      try {
        s = await navigator.mediaDevices.getUserMedia({ video, audio: true });
        setHasMic(true);
      } catch {
        try {
          s = await navigator.mediaDevices.getUserMedia({ video }); // 마이크를 거부해도 사진·소리 없는 영상은 찍게
          setHasMic(false);
        } catch {
          if (!cancelled) setState("failed");
          return;
        }
      }
      if (cancelled) return s.getTracks().forEach((t) => t.stop());
      stream.current = s;
      const v = view.current;
      if (v) {
        v.srcObject = s;
        // 영상 크기를 알기 전(videoWidth 0)에 셔터를 켜면 눌러도 사진이 안 찍힌다 → 크기를 안 뒤에 준비 완료
        if (!v.videoWidth) await new Promise((ok) => v.addEventListener("loadedmetadata", ok, { once: true }));
        if (cancelled) return;
      }
      setState("ready");
    }
    start();
    return () => {
      cancelled = true;
      stream.current?.getTracks().forEach((t) => t.stop()); // 화면을 떠나면 카메라를 끈다
    };
  }, [facing]);

  // 찍어 둔 미리보기 URL은 화면을 떠날 때 해제
  const shotsRef = useRef(shots);
  shotsRef.current = shots;
  useEffect(() => () => shotsRef.current.forEach((s) => URL.revokeObjectURL(s.url)), []);

  function add(file: File, video: boolean) {
    setShots((xs) => [...xs, { file, url: URL.createObjectURL(file), video }]);
  }

  function photo() {
    const v = view.current;
    if (!v || !v.videoWidth) return;
    const c = document.createElement("canvas");
    c.width = v.videoWidth;
    c.height = v.videoHeight;
    c.getContext("2d")?.drawImage(v, 0, 0);
    c.toBlob((b) => b && add(new File([b], `photo-${Date.now()}.jpg`, { type: "image/jpeg" }), false), "image/jpeg", 0.92);
  }

  function startVideo() {
    const t = recorderType();
    if (!t || !stream.current) return setMsg("이 브라우저에서는 영상을 찍을 수 없어요. 사진은 찍을 수 있어요.");
    const chunks: Blob[] = [];
    let size = 0;
    const r = new MediaRecorder(stream.current, { mimeType: t.mime });
    r.ondataavailable = (e) => {
      chunks.push(e.data);
      size += e.data.size;
      if (size > MAX_VIDEO_BYTES * 0.95) stopVideo(); // 서버 한도(100MB) 전에 멈춤
    };
    r.onstop = () => {
      const type = t.mime.split(";")[0];
      const blob = new Blob(chunks, { type });
      if (blob.size) add(new File([blob], `video-${Date.now()}.${t.ext}`, { type }), true);
    };
    r.start(1000);
    rec.current = r;
    setRecording(true);
    setElapsed(0);
    const began = Date.now();
    tick.current = window.setInterval(() => {
      const sec = (Date.now() - began) / 1000;
      setElapsed(sec);
      if (sec >= MAX_VIDEO_SECONDS) stopVideo();
    }, 100);
  }

  function stopVideo() {
    if (tick.current) window.clearInterval(tick.current);
    tick.current = null;
    if (rec.current?.state === "recording") rec.current.stop();
    rec.current = null;
    setRecording(false);
  }

  function down() {
    if (state !== "ready" || full) return;
    setMsg("");
    hold.current = window.setTimeout(() => {
      hold.current = null;
      startVideo();
    }, HOLD_MS);
  }

  function up() {
    if (hold.current) {
      // 짧게 눌렀다 뗌 = 사진
      window.clearTimeout(hold.current);
      hold.current = null;
      photo();
    } else if (recording) {
      stopVideo();
    }
  }

  function next() {
    setCaptures(shots.map((s) => s.file));
    shots.forEach((s) => URL.revokeObjectURL(s.url)); // 올리기 화면이 파일에서 새로 만든다
    setShots([]);
    nav("/upload", { replace: true });
  }

  const last = shots[shots.length - 1];
  const progress = Math.min(1, elapsed / MAX_VIDEO_SECONDS);
  return (
    <div className="camera" data-testid="camera">
      <video ref={view} className={facing === "user" ? "live mirror" : "live"} autoPlay playsInline muted />

      <div className="cam-top">
        <button className="cam-btn" aria-label="닫기" onClick={() => nav(-1)}><Icon name="x" size={26} /></button>
        {recording && <span className="rec-time" role="status">{Math.floor(elapsed)}초 / {MAX_VIDEO_SECONDS}초</span>}
        <button className="cam-btn" aria-label="카메라 전환" disabled={recording || state !== "ready"}
          onClick={() => setFacing(facing === "user" ? "environment" : "user")}><Icon name="flip" size={24} /></button>
      </div>

      {state === "failed" && (
        <div className="cam-fail" role="alert">
          <Icon name="camera" size={34} />
          <p>카메라를 켤 수 없어요.</p>
          <p className="sub">브라우저에서 카메라 권한을 허용했는지 확인해 주세요.</p>
          <Link className="btn pop" to="/upload" replace>앨범에서 고르기</Link>
        </div>
      )}

      <div className="cam-bottom">
        <div className="cam-side left">
          {last && (
            <>
              <span className="shots" aria-label={`찍은 것 ${shots.length}개`}>
                {last.video ? <video src={last.url} muted playsInline /> : <img src={last.url} alt="" />}
                {shots.length > 1 && <b>{shots.length}</b>}
              </span>
              <button className="cam-next" aria-label="올리기 화면으로" onClick={next} disabled={recording}><Icon name="chevron-right" size={24} /></button>
            </>
          )}
        </div>

        <button className={recording ? "shutter rec" : "shutter"} aria-label="누르면 사진, 꾹 누르면 영상"
          disabled={state !== "ready" || (full && !recording)}
          style={{ ["--p" as string]: progress }}
          onPointerDown={down} onPointerUp={up} onPointerLeave={() => recording && up()} onPointerCancel={up}
          onContextMenu={(e) => e.preventDefault()}
          onKeyDown={(e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); if (!e.repeat) photo(); } }}>
          <i />
        </button>

        <div className="cam-side right">
          {!recording && state !== "failed" && <Link className="cam-btn" to="/upload" replace aria-label="앨범에서 고르기"><Icon name="image" size={26} /></Link>}
        </div>
      </div>

      <p className="cam-hint" role="status">
        {msg || (full ? `한 번에 ${MAX_ITEMS}개까지예요. > 를 눌러 올려 주세요.` : recording ? "손을 떼면 멈춰요" : `누르면 사진, 꾹 누르면 영상${hasMic ? "" : "(소리 없음)"}`)}
      </p>
    </div>
  );
}
