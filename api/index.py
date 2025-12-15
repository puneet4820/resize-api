from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import Response, JSONResponse
from PIL import Image, ImageOps
import io, uuid, zipfile

app = FastAPI(title="Resize Dual (Custom Desktop+Mobile)")

DEFAULT_DESKTOP = (1920, 1080)
DEFAULT_MOBILE  = (1080, 1920)

# ---------- helpers ----------
async def _open_image(upload: UploadFile) -> Image.Image:
    data = await upload.read()
    if not data:
        raise ValueError("Empty file upload")
    img = Image.open(io.BytesIO(data))
    img = ImageOps.exif_transpose(img)
    return img.convert("RGBA")

def _norm_bbox_to_px(img: Image.Image, x1: int, y1: int, x2: int, y2: int):
    w, h = img.size

    def clamp(v, lo, hi):
        return max(lo, min(hi, v))

    px1 = int(round((x1 / 1000.0) * w))
    py1 = int(round((y1 / 1000.0) * h))
    px2 = int(round((x2 / 1000.0) * w))
    py2 = int(round((y2 / 1000.0) * h))

    px1 = clamp(px1, 0, w - 1)
    py1 = clamp(py1, 0, h - 1)
    px2 = clamp(px2, 1, w)
    py2 = clamp(py2, 1, h)

    if px2 <= px1:
        px2 = min(w, px1 + 1)
    if py2 <= py1:
        py2 = min(h, py1 + 1)

    return (px1, py1, px2, py2)

def _resize_cover(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    src_w, src_h = img.size
    src_ratio = src_w / src_h
    tgt_ratio = target_w / target_h

    if src_ratio > tgt_ratio:
        new_h = target_h
        new_w = int(round(new_h * src_ratio))
    else:
        new_w = target_w
        new_h = int(round(new_w / src_ratio))

    resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    left = (new_w - target_w) // 2
    top = (new_h - target_h) // 2
    return resized.crop((left, top, left + target_w, top + target_h))

def _to_jpeg_bytes(img_rgba: Image.Image, quality: int = 90) -> bytes:
    rgb = Image.new("RGB", img_rgba.size, (255, 255, 255))
    rgb.paste(img_rgba, mask=img_rgba.split()[-1])
    out = io.BytesIO()
    rgb.save(out, format="JPEG", quality=quality, optimize=True)
    return out.getvalue()

def _safe_size(w: int, h: int, default):
    """Basic validation; avoids 0/negative sizes."""
    try:
        w = int(w)
        h = int(h)
    except Exception:
        return default
    if w < 1 or h < 1:
        return default
    if w > 6000 or h > 6000:
        raise ValueError("Requested size too large (max 6000x6000).")
    return (w, h)

# ---------- routes ----------
@app.get("/health")
def health():
    return {
        "ok": True,
        "defaults": {
            "desktop": DEFAULT_DESKTOP,
            "mobile": DEFAULT_MOBILE
        }
    }

@app.post("/process-dual")
async def process_dual(
    file: UploadFile = File(...),

    # bbox optional, defaults to full image
    bbox_x1: int = Form(0),
    bbox_y1: int = Form(0),
    bbox_x2: int = Form(1000),
    bbox_y2: int = Form(1000),

    # custom output sizes (optional overrides)
    desktop_w: int = Form(DEFAULT_DESKTOP[0]),
    desktop_h: int = Form(DEFAULT_DESKTOP[1]),
    mobile_w: int = Form(DEFAULT_MOBILE[0]),
    mobile_h: int = Form(DEFAULT_MOBILE[1]),

    jpg_quality: int = Form(90),
):
    try:
        original = await _open_image(file)

        # clamp/validate sizes
        desktop_size = _safe_size(desktop_w, desktop_h, DEFAULT_DESKTOP)
        mobile_size  = _safe_size(mobile_w, mobile_h, DEFAULT_MOBILE)

        # crop once (default bbox = full image)
        px_bbox = _norm_bbox_to_px(original, bbox_x1, bbox_y1, bbox_x2, bbox_y2)
        working = original.crop(px_bbox)

        # resize
        desktop_img = _resize_cover(working, desktop_size[0], desktop_size[1])
        mobile_img  = _resize_cover(working, mobile_size[0],  mobile_size[1])

        q = int(max(50, min(95, int(jpg_quality))))
        desktop_bytes = _to_jpeg_bytes(desktop_img, quality=q)
        mobile_bytes  = _to_jpeg_bytes(mobile_img,  quality=q)

        # zip output
        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr(f"desktop_{desktop_size[0]}x{desktop_size[1]}.jpg", desktop_bytes)
            z.writestr(f"mobile_{mobile_size[0]}x{mobile_size[1]}.jpg",  mobile_bytes)

        uid = uuid.uuid4().hex[:8]
        headers = {
            "Content-Disposition": f'attachment; filename="resized_{uid}.zip"',
            "X-BBox-PX": f"{px_bbox[0]},{px_bbox[1]},{px_bbox[2]},{px_bbox[3]}",
            "X-Desktop-Size": f"{desktop_size[0]}x{desktop_size[1]}",
            "X-Mobile-Size": f"{mobile_size[0]}x{mobile_size[1]}",
        }

        return Response(content=zip_buf.getvalue(), media_type="application/zip", headers=headers)

    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)
