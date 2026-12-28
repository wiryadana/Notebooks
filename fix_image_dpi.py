from pathlib import Path
from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = None
RESAMPLE = getattr(Image, "Resampling", Image).LANCZOS
FOLDERS = [Path("images"), Path("image")]
EXTS = {".jpg", ".jpeg", ".png"}
MAX_PX = 2400

fixed = 0
for folder in FOLDERS:
    if not folder.exists():
        continue
    for p in folder.rglob("*"):
        if p.suffix.lower() not in EXTS:
            continue
        try:
            with Image.open(p) as im:
                w, h = im.size
                dpi = im.info.get("dpi", (72, 72))
                dpi_x = float(dpi[0]) if isinstance(dpi, (tuple, list)) and len(dpi) >= 2 and dpi[0] else 72.0
                dpi_y = float(dpi[1]) if isinstance(dpi, (tuple, list)) and len(dpi) >= 2 and dpi[1] else 72.0

                pt_w = (w / dpi_x) * 72.27 if dpi_x > 0 else 99999
                pt_h = (h / dpi_y) * 72.27 if dpi_y > 0 else 99999

                needs_fix = (
                    pt_w > 14000
                    or pt_h > 14000
                    or dpi_x < 72
                    or dpi_y < 72
                    or max(w, h) > MAX_PX
                    or p.name == "biva_rxc_graph.jpg"
                )
                if not needs_fix:
                    continue

                im = ImageOps.exif_transpose(im)
                if max(im.size) > MAX_PX:
                    im.thumbnail((MAX_PX, MAX_PX), RESAMPLE)

                if p.suffix.lower() in {".jpg", ".jpeg"}:
                    if im.mode not in ("RGB", "L"):
                        im = im.convert("RGB")
                    im.save(p, format="JPEG", quality=92, dpi=(300, 300))
                else:
                    im.save(p, format="PNG", dpi=(300, 300))

                print(f"FIXED: {p} ({w}x{h} @ {dpi_x:.1f}x{dpi_y:.1f} dpi -> {im.size[0]}x{im.size[1]} @ 300 dpi)")
                fixed += 1
        except Exception as e:
            print(f"ERROR: {p} -> {e}")

print(f"\nSelesai. Total file diperbaiki: {fixed}")
