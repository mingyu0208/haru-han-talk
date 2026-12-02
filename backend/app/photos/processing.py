"""업로드 이미지 검증·정제.

순서가 중요하다:
  1) 매직바이트로 형식 판별(파일명·Content-Type은 믿지 않음)
  2) 헤더만 읽어 픽셀 수 확인 → 압축 폭탄은 디코딩 전에 거부
  3) 디코딩, EXIF 날짜 추출, 회전 보정
  4) 새 JPEG로 다시 저장 → EXIF(GPS 포함)·ICC·주석 등 메타데이터가 모두 빠진다
"""

import io
import warnings
from dataclasses import dataclass
from datetime import date, datetime

import pillow_heif
from PIL import Image, ImageOps

pillow_heif.register_heif_opener()

MAX_PIXELS = 40_000_000
MAX_EDGE = 2048
THUMB_EDGE = 400
JPEG_QUALITY = 85

# Pillow 자체 폭탄 방어도 우리 한도에 맞춘다(우리 검사가 먼저 걸리지만 이중 방어).
Image.MAX_IMAGE_PIXELS = MAX_PIXELS

_EXIF_IFD = 0x8769
_DATETIME_ORIGINAL = 0x9003
_DATETIME = 0x0132
_HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1"}
_PIL_FORMATS = {"jpeg": "JPEG", "png": "PNG", "webp": "WEBP", "heic": "HEIF"}


class InvalidImage(Exception):
    pass


class TooManyPixels(Exception):
    pass


@dataclass(frozen=True)
class Processed:
    image: bytes
    thumb: bytes
    width: int
    height: int
    taken_date: date | None


def sniff_type(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[4:8] == b"ftyp" and data[8:12] in _HEIC_BRANDS:
        return "heic"
    return None


def _exif_date(img: Image.Image) -> date | None:
    exif = img.getexif()
    raw = exif.get_ifd(_EXIF_IFD).get(_DATETIME_ORIGINAL) or exif.get(_DATETIME)
    if not isinstance(raw, str):
        return None
    try:
        # EXIF 시각에는 시간대가 없다: 카메라에 찍힌 날짜를 그대로 달력 날짜로 쓴다.
        return datetime.strptime(raw.strip("\x00 ")[:19], "%Y:%m:%d %H:%M:%S").date()
    except ValueError:
        return None


def _to_jpeg(img: Image.Image) -> bytes:
    if img.mode != "RGB":
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))  # 투명 부분은 흰 배경
        bg.paste(rgba, mask=rgba.getchannel("A"))
        img = bg
    buf = io.BytesIO()
    # exif·icc_profile을 넘기지 않으므로 메타데이터 없는 새 파일이 된다.
    img.save(buf, "JPEG", quality=JPEG_QUALITY, optimize=True)
    return buf.getvalue()


def process_image(data: bytes) -> Processed:
    kind = sniff_type(data)
    if kind is None:
        raise InvalidImage
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(data))  # 헤더만 읽음(아직 디코딩 안 함)
            if img.format != _PIL_FORMATS[kind]:  # 매직바이트와 실제 형식 불일치
                raise InvalidImage
            w, h = img.size
            if w * h > MAX_PIXELS:
                raise TooManyPixels
            img.seek(0)  # 애니메이션이면 첫 프레임만
            img.load()
    except (TooManyPixels, InvalidImage):
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise TooManyPixels from None
    except Exception as exc:  # 깨진 파일: Pillow는 다양한 예외를 낸다
        raise InvalidImage from exc

    taken = _exif_date(img)
    img = ImageOps.exif_transpose(img)  # 회전 지시를 픽셀에 반영
    img.thumbnail((MAX_EDGE, MAX_EDGE))
    main = _to_jpeg(img)
    thumb_img = img.copy()
    thumb_img.thumbnail((THUMB_EDGE, THUMB_EDGE))
    return Processed(
        image=main,
        thumb=_to_jpeg(thumb_img),
        width=img.width,
        height=img.height,
        taken_date=taken,
    )
