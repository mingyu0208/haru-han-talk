"""이미지 처리 단위 테스트 (DB·저장소 불필요). docs/04-plan.md 4단계."""

import io
import struct
import zlib
from datetime import date

import pytest
from PIL import Image

from app.photos.processing import (
    MAX_PIXELS,
    InvalidImage,
    TooManyPixels,
    process_image,
    sniff_type,
)

GPS_IFD = 0x8825
EXIF_IFD = 0x8769
ORIENTATION = 0x0112
DATETIME_ORIGINAL = 0x9003


def jpeg_with_exif(w=60, h=40, orientation=None, taken="2026:11:30 23:59:00", gps=True) -> bytes:
    img = Image.new("RGB", (w, h), (200, 30, 30))
    exif = Image.Exif()
    if orientation:
        exif[ORIENTATION] = orientation
    if taken:
        exif.get_ifd(EXIF_IFD)[DATETIME_ORIGINAL] = taken
    if gps:
        exif.get_ifd(GPS_IFD).update(
            {1: "N", 2: (37.0, 33.0, 59.0), 3: "E", 4: (126.0, 58.0, 41.0)}
        )
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif.tobytes())
    return buf.getvalue()


def png_bytes(w=30, h=20, mode="RGBA") -> bytes:
    buf = io.BytesIO()
    Image.new(mode, (w, h)).save(buf, "PNG")
    return buf.getvalue()


def png_header_only(w: int, h: int) -> bytes:
    """IHDR만 거대한 PNG (실제 픽셀 데이터는 거의 없음) = 압축 폭탄 흉내."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(b"\x00" * 10))
        + chunk(b"IEND", b"")
    )


# ---------- 형식 판별 (매직바이트) ----------


def test_sniff_by_magic_bytes_not_filename():
    assert sniff_type(jpeg_with_exif()) == "jpeg"
    assert sniff_type(png_bytes()) == "png"
    assert sniff_type(b"<?php system($_GET['c']); ?>") is None  # .jpg로 이름만 바꾼 PHP


def test_webp_and_heic_magic():
    buf = io.BytesIO()
    Image.new("RGB", (8, 8)).save(buf, "WEBP")
    assert sniff_type(buf.getvalue()) == "webp"
    assert sniff_type(b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic") == "heic"
    assert sniff_type(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00") is None  # 동영상(MP4)은 거부


def test_php_renamed_to_jpg_rejected():
    with pytest.raises(InvalidImage):
        process_image(b"<?php echo 1; ?>" + b"\x00" * 100)


def test_magic_ok_but_body_broken_rejected():
    with pytest.raises(InvalidImage):
        process_image(b"\xff\xd8\xff\xe0" + b"garbage" * 50)


# ---------- 메타데이터 제거 ----------


def test_gps_and_all_exif_removed_from_output():
    src = jpeg_with_exif(gps=True)
    assert b"Exif" in src
    out = process_image(src)
    for blob in (out.image, out.thumb):
        assert b"Exif" not in blob
        reopened = Image.open(io.BytesIO(blob))
        assert dict(reopened.getexif()) == {}
        assert reopened.format == "JPEG"


# ---------- 촬영 날짜 ----------


def test_taken_date_from_exif():
    assert process_image(jpeg_with_exif(taken="2026:11:30 23:59:00")).taken_date == date(
        2026, 11, 30
    )


@pytest.mark.parametrize("taken", [None, "0000:00:00 00:00:00", "garbage", "2026:13:45 99:99:99"])
def test_missing_or_bad_exif_date_gives_none(taken):
    assert process_image(jpeg_with_exif(taken=taken)).taken_date is None


# ---------- 회전 보정 ----------


def test_orientation_applied_then_removed():
    out = process_image(jpeg_with_exif(w=60, h=40, orientation=6))  # 90도 회전 지시
    assert (out.width, out.height) == (40, 60)
    assert Image.open(io.BytesIO(out.image)).size == (40, 60)


# ---------- 크기 제한 ----------


def test_decompression_bomb_rejected_before_decoding():
    bomb = png_header_only(20000, 20000)  # 4억 픽셀, 파일은 수십 바이트
    assert len(bomb) < 200
    with pytest.raises(TooManyPixels):
        process_image(bomb)


def test_pixel_limit_boundary():
    assert MAX_PIXELS == 40_000_000
    with pytest.raises(TooManyPixels):
        process_image(png_header_only(40_000_001, 1))


def test_large_image_is_downscaled_and_thumbnail_made():
    buf = io.BytesIO()
    Image.new("RGB", (4000, 3000), (10, 120, 200)).save(buf, "JPEG")
    out = process_image(buf.getvalue())
    assert max(out.width, out.height) == 2048
    assert max(Image.open(io.BytesIO(out.thumb)).size) == 400


def test_transparent_png_becomes_jpeg():
    out = process_image(png_bytes(mode="RGBA"))
    assert Image.open(io.BytesIO(out.image)).mode == "RGB"


def test_real_heic_is_accepted_and_converted_to_jpeg():
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (0, 200, 150)).save(buf, "HEIF")
    data = buf.getvalue()
    assert sniff_type(data) == "heic"
    out = process_image(data)
    assert Image.open(io.BytesIO(out.image)).format == "JPEG"
    assert (out.width, out.height) == (64, 48)


@pytest.mark.parametrize("fmt", ["GIF", "BMP", "TIFF"])
def test_formats_outside_allowlist_rejected(fmt):
    buf = io.BytesIO()
    Image.new("RGB", (8, 8)).save(buf, fmt)
    with pytest.raises(InvalidImage):
        process_image(buf.getvalue())


def test_svg_rejected():
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    with pytest.raises(InvalidImage):
        process_image(svg)
