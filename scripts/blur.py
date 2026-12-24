#!/usr/bin/env python3
"""사진의 일부 또는 전체를 되돌릴 수 없게 모자이크하고 촬영 정보(EXIF)를 지운다.
사용법: python3 scripts/blur.py 원본.jpg 결과.jpg all
        python3 scripts/blur.py 원본.jpg 결과.jpg x1,y1,x2,y2 [x1,y1,x2,y2 ...]   (좌표는 0~1 비율)"""
import sys

from PIL import Image, ImageFilter, ImageOps

if len(sys.argv) < 4:
    sys.exit(__doc__)
src, dst, areas = sys.argv[1], sys.argv[2], sys.argv[3:]
img = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
w, h = img.size
for area in areas:
    x1, y1, x2, y2 = (0, 0, 1, 1) if area == "all" else map(float, area.split(","))
    if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
        sys.exit(f"좌표가 잘못되었습니다: {area}")
    box = (int(x1 * w), int(y1 * h), max(int(x2 * w), int(x1 * w) + 1), max(int(y2 * h), int(y1 * h) + 1))
    part = img.crop(box)
    # 전체는 가로 24칸, 일부는 긴 쪽 6칸만 남겨 번호판과 얼굴을 알아볼 수 없게 한다
    cells = 24 if area == "all" else 6
    scale = cells / max(part.size)
    small = part.resize((max(1, round(part.width * scale)), max(1, round(part.height * scale))), Image.BOX)
    block = small.resize(part.size, Image.NEAREST).filter(ImageFilter.GaussianBlur(max(part.size) / cells / 5))
    img.paste(block, box[:2])
clean = Image.new("RGB", img.size)
clean.paste(img)
clean.save(dst, quality=92)
