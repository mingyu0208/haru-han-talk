"""영상 처리: 검사 → MP4(H.264/AAC)로 다시 만들기 → 첫 화면(포스터) 사진 만들기.

보안 원칙(사진 처리와 같음 + 영상 특유의 것):
- 받은 파일을 그대로 저장하거나 내려주지 않는다. 항상 새로 인코딩한 결과만 저장한다.
  → 위치(GPS)·기기 정보·촬영 시각 같은 메타데이터가 남지 않는다(-map_metadata -1).
- 디코딩은 ffmpeg를 '별도 프로세스'로 돌린다. 악성 파일이 디코더 버그를 노려도 서버 프로세스와
  분리되고, 시간 제한(timeout)과 리눅스에서는 CPU·메모리 제한(rlimit)이 걸린다.
- 입력 형식은 매직바이트로 MP4/MOV(ftyp)와 WebM(EBML)만 받고, ffmpeg에도 그 형식(-f)과
  로컬 파일 프로토콜만 허용한다(-protocol_whitelist file): 파일 안의 외부 URL·다른 파일 참조 차단.
- 길이는 파일에 적힌 값을 믿지 않는다(브라우저가 녹화한 WebM은 길이가 비어 있기도 함).
  최대 길이+0.5초까지만 변환한 뒤, 결과물 길이로 판정한다.
"""

import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import BinaryIO

import imageio_ffmpeg

from app.core.time import KST
from app.photos.processing import InvalidImage, Processed, TooManyPixels, process_image

MAX_SECONDS = 60
MAX_VIDEO_BYTES = 100 * 1024 * 1024
MAX_EDGE = 1280
TIMEOUT_SECONDS = 150
_CPU_SECONDS = 180
_MEMORY_BYTES = 2 * 1024**3
_CHUNK = 1024 * 1024

_DURATION = re.compile(r"Duration: (\d+):(\d{2}):(\d{2}(?:\.\d+)?)")
_CREATED = re.compile(r"creation_time\s*:\s*(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})")


class InvalidVideo(Exception):
    pass


class VideoTooLong(Exception):
    pass


class VideoTooLarge(Exception):
    pass


@dataclass(frozen=True)
class ProcessedVideo:
    video: bytes  # MP4, 메타데이터 없음
    poster: Processed  # 첫 화면: 사진과 같은 처리(큰 것·썸네일·가로세로)
    duration_ms: int
    taken_date: date | None


def sniff_video(head: bytes) -> str | None:
    """ffmpeg 입력 형식 이름. MP4·MOV(아이폰·사파리 녹화)와 WebM(크롬 녹화)만."""
    if len(head) >= 12 and head[4:8] == b"ftyp":
        return "mov"  # mov 디먹서가 mp4·mov·3gp를 모두 읽는다
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return "matroska"  # webm 포함
    return None


def _limits() -> None:  # pragma: no cover - 리눅스 자식 프로세스에서만 실행
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (_CPU_SECONDS, _CPU_SECONDS))
    resource.setrlimit(resource.RLIMIT_AS, (_MEMORY_BYTES, _MEMORY_BYTES))


def _ffmpeg(args: list[str]) -> subprocess.CompletedProcess:
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-nostdin", *args]
    try:
        return subprocess.run(  # noqa: S603 - 고정된 실행 파일, 셸 없음, 인자는 우리가 만든 값
            cmd,
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
            preexec_fn=_limits if sys.platform != "win32" else None,  # noqa: PLW1509
        )
    except subprocess.TimeoutExpired:
        raise InvalidVideo from None


def _save_limited(src: BinaryIO, path: str) -> bytes:
    """크기 제한을 지키며 디스크에 쓴다(메모리에 통째로 올리지 않음). 앞부분을 돌려준다."""
    size, head = 0, b""
    with open(path, "wb") as out:
        while chunk := src.read(_CHUNK):
            size += len(chunk)
            if size > MAX_VIDEO_BYTES:
                raise VideoTooLarge
            if not head:
                head = chunk[:16]
            out.write(chunk)
    return head


def _seconds(text: str) -> float | None:
    m = _DURATION.search(text)
    if not m:
        return None
    h, mi, s = m.groups()
    return int(h) * 3600 + int(mi) * 60 + float(s)


def _taken(input_info: str) -> date | None:
    m = _CREATED.search(input_info)
    if not m:
        return None
    try:
        dt = datetime.fromisoformat(m.group(1)).replace(tzinfo=UTC)
    except ValueError:
        return None
    d = dt.astimezone(KST).date()
    return d if date(1900, 1, 1) <= d <= datetime.now(KST).date() else None


def process_video(src: BinaryIO) -> ProcessedVideo:
    with tempfile.TemporaryDirectory(prefix="haru-video-") as tmp:
        raw, out, poster = (os.path.join(tmp, n) for n in ("in.bin", "out.mp4", "poster.jpg"))
        fmt = sniff_video(_save_limited(src, raw))
        if fmt is None:
            raise InvalidVideo

        # 긴 변을 MAX_EDGE 이하로(짝수 크기: yuv420p 요구). 회전 정보는 ffmpeg가 기본으로
        # 픽셀에 반영한 뒤(autorotate) 이 필터가 돈다.
        long_edge = f"trunc(min({MAX_EDGE},%s)/2)*2"
        scale = (
            f"scale=w='if(gte(iw,ih),{long_edge % 'iw'},-2)'"
            f":h='if(gte(iw,ih),-2,{long_edge % 'ih'})'"
        )
        r = _ffmpeg(
            [
                "-v", "info",
                "-protocol_whitelist", "file",
                "-f", fmt,
                "-i", raw,
                "-map", "0:v:0", "-map", "0:a:0?",
                "-map_metadata", "-1", "-map_chapters", "-1", "-sn", "-dn",
                "-vf", scale,
                "-fpsmax", "30",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-ac", "2",
                "-movflags", "+faststart", "-fflags", "+bitexact",
                "-threads", "2",
                "-t", f"{MAX_SECONDS + 0.5}",
                "-f", "mp4", out,
            ]
        )  # fmt: skip
        if r.returncode != 0 or not os.path.exists(out):
            raise InvalidVideo
        input_info = r.stderr.decode("utf-8", "replace").split("Output #0", 1)[0]

        # 결과물 길이로 판정(입력 파일에 적힌 길이는 믿지 않음)
        info = _ffmpeg(["-f", "mp4", "-i", out]).stderr.decode("utf-8", "replace")
        seconds = _seconds(info)
        if seconds is None or seconds <= 0:
            raise InvalidVideo
        if seconds > MAX_SECONDS + 0.1:
            raise VideoTooLong

        p = _ffmpeg(["-v", "error", "-f", "mp4", "-i", out, "-frames:v", "1", "-f", "image2",
                     "-c:v", "mjpeg", "-q:v", "3", poster])  # fmt: skip
        if p.returncode != 0 or not os.path.exists(poster):
            raise InvalidVideo
        with open(poster, "rb") as f:
            try:
                still = process_image(f.read())
            except (InvalidImage, TooManyPixels):
                raise InvalidVideo from None
        with open(out, "rb") as f:
            video = f.read()
    return ProcessedVideo(
        video=video,
        poster=still,
        duration_ms=round(seconds * 1000),
        taken_date=_taken(input_info),
    )
