import struct
from PIL import Image


def save_jpg(dst, im):
    jpg = dst.with_suffix(".jpg")
    tmp = jpg.with_suffix(".jpg.part")
    canvas = Image.new("RGB", im.size, "white")
    canvas.paste(im, mask=im.getchannel("A"))
    try:
        canvas.save(tmp, "JPEG", quality=96, subsampling=0, dpi=(300, 300))
        tmp.rename(jpg)
    finally:
        tmp.unlink(missing_ok=True)
    return jpg


def write_psd(path, im):
    # PSD v1, one editable layer and merged transparency, planar raw data.
    w, h = im.size
    if max(w, h) > 30000 or w * h * 8 + 512 >= 2**31:
        raise ValueError("PSD 크기 제한 초과")

    def pack(fmt, *values):
        return struct.pack(">" + fmt, *values)

    channels = b"".join(pack("hI", i, w * h + 2) for i in (0, 1, 2, -1))
    extra = bytes(8) + b"\x06Cutout\x00"
    record = (
        pack("h4IH", -1, 0, 0, h, w, 4)
        + channels
        + b"8BIMnorm"
        + bytes([255, 0, 0, 0])
        + pack("I", len(extra))
        + extra
    )
    length = len(record) + 4 * (2 + w * h)
    with path.open("wb") as f:
        f.write(b"8BPS" + pack("H6xHIIHH", 1, 4, h, w, 8, 3))
        f.write(pack("II", 0, 28) + b"8BIM" + pack("HHI", 1005, 0, 16))
        f.write(pack("IHH", 300 << 16, 1, 1) * 2)
        f.write(pack("II", length + 8, length) + record)
        for c in "RGBA":
            f.write(bytes(2))
            f.write(im.getchannel(c).tobytes())
        f.write(bytes(6))
        for c in "RGBA":
            f.write(im.getchannel(c).tobytes())
