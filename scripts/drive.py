"""사진 속 차를 달리는 것처럼 움직인다. reel.py가 쓴다.

필요한 것 두 가지 (없으면 reel.py가 사진을 천천히 확대만 한다)
1. photos/<사진이름>.mask.png  차만 흰색인 흑백 그림. scripts/cutout.mjs가 만든다
2. content.json의 "drive": {"사진.jpg": {"to": "left", "wheels": [[중심x, 중심y, 가로반지름, 세로반지름], ...]}}
   to는 차 앞이 향한 쪽(화면 기준), wheels는 원본 사진 픽셀로 잰 휠(타이어 안쪽 금속 부분)

배경이 있는 사진은 그 배경을, 스튜디오 사진은 밤 도로를 새로 그려 차 뒤로 흘려보낸다."""
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

FPS = 30
SPIN = 5.2  # 바퀴가 1초에 도는 각도(라디안)를 휠 살이 보이는 정도로 늦춘 값


def fill_rows(im, hole):
    """차가 있던 자리를 같은 줄의 양옆 색으로 메운다."""
    out = im.astype(np.float32)
    xs = np.arange(im.shape[1])
    for y in np.flatnonzero(hole.any(1)):
        ok = ~hole[y]
        if ok.sum() < 20:
            continue
        for c in range(3):
            out[y, ~ok, c] = np.interp(xs[~ok], xs[ok], out[y, ok, c])
    return out


def night(h, w, horizon):
    """스튜디오 사진용 밤 도로. 좌우가 이어지는 그림."""
    rng = np.random.default_rng(3)
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        k = y / horizon if y < horizon else 1 - (y - horizon) / (h - horizon)
        d.line([(0, y), (w, y)], fill=(int(10 + 26 * k), int(13 + 30 * k), int(26 + 52 * k)) if y < horizon else (int(24 + 14 * k), int(26 + 15 * k), int(34 + 20 * k)))
    colors = [(255, 190, 110), (255, 220, 170), (120, 170, 255), (255, 90, 70), (200, 225, 255)]
    x = 0
    while x < w - 60:  # 건물과 창문 불빛
        bw, top = int(rng.integers(70, 190)), int(horizon * rng.uniform(.12, .75))
        d.rectangle([x, top, x + bw, horizon], fill=(16, 20, 38))
        for _ in range(int(bw * (horizon - top) / 2600)):
            wx, wy = x + int(rng.integers(6, bw - 6)), int(rng.integers(top + 6, horizon))
            color = colors[int(rng.integers(5))]
            d.rectangle([wx, wy, wx + int(rng.integers(8, 26)), wy + 5], fill=tuple(int(c * rng.uniform(.35, .9)) for c in color))
        x += bw + int(rng.integers(0, 50))
    for x in range(0, w, w // 6):  # 가로등
        d.ellipse([x + 60, horizon * .3, x + 104, horizon * .3 + 30], fill=(255, 236, 205))
    rail = int(horizon * .93)
    d.rectangle([0, rail, w, rail + 7], fill=(150, 160, 185))
    for x in range(0, w, w // 12):
        d.rectangle([x, rail, x + 16, horizon + 6], fill=(230, 120, 70))
    lane = int(horizon + (h - horizon) * .93)
    for x in range(0, w, w // 3):
        d.rectangle([x, lane, x + w // 6, lane + 13], fill=(235, 235, 225))
    a = np.asarray(im, np.float32).copy()
    a[horizon:] += rng.normal(0, 9, (h - horizon, w, 1))
    a[horizon:] += np.asarray(im.crop((0, horizon - (h - horizon), w, horizon)).transpose(Image.FLIP_TOP_BOTTOM).filter(ImageFilter.GaussianBlur(14)), np.float32) * .35 if horizon >= h - horizon else 0
    return a


def smear(a, lengths):
    """줄마다 다른 길이로 가로 흐림. 좌우가 이어진 그림이어야 한다."""
    w = a.shape[1]
    out = np.empty(a.shape, np.uint8)
    for y, n in enumerate(lengths):
        n = min(int(n), w - 1)
        if n > 1:
            s = np.cumsum(np.concatenate([np.zeros((1, 3)), a[y], a[y, :n]]), 0)
            row = np.roll((s[n:n + w] - s[:w]) / n, n // 2, 0)
        else:
            row = a[y]
        out[y] = np.clip(row, 0, 255)
    return out


def under(mask):
    """차 아래쪽을 잇는 선(바퀴와 바퀴를 직선으로). [(x, y)]"""
    pts = [(x, int(np.flatnonzero(mask[:, x])[-1])) for x in np.flatnonzero(mask.any(0))]
    hull = []
    for p in pts:
        while len(hull) > 1 and (hull[-1][0] - hull[-2][0]) * (p[1] - hull[-2][1]) - (hull[-1][1] - hull[-2][1]) * (p[0] - hull[-2][0]) >= 0:
            hull.pop()
        hull.append(p)
    return hull


class Drive:
    def __init__(self, photo, mask, spec, box, size, enter, leave):
        """box: 원본 사진에서 쓸 영역, size: 화면 크기, enter: 들어오기 시작하는 거리(화면 폭 비율), leave: 끝에 화면 밖으로 나갈지"""
        w, h = self.size = size
        self.sign = -1 if spec["to"] == "left" else 1
        self.enter, self.leave = enter, leave
        scale = w / (box[2] - box[0])
        im = photo.resize(size, Image.LANCZOS, box=box)
        m = mask.convert("L").filter(ImageFilter.MinFilter(3)).resize(size, Image.LANCZOS, box=box)
        solid = np.asarray(m) > 128
        rows, cols = np.flatnonzero(solid.any(1)), np.flatnonzero(solid.any(0))
        top, bottom = int(rows[0]), int(rows[-1])
        self.car, self.mask = im, m

        rgb = np.asarray(im)
        hole = np.asarray(m.filter(ImageFilter.MaxFilter(15))) > 8
        around = rgb[~hole]
        studio = around.max(1).astype(int) - around.min(1)
        self.studio = studio.mean() < 12  # 배경에 색이 거의 없으면 스튜디오 사진
        horizon = int(top + (bottom - top) * .5)
        if self.studio:
            tile = night(h, w * 2, horizon)
        else:
            low = hole.copy()  # 차 밑 그림자까지 메운다
            low[bottom - (bottom - top) // 6:min(bottom + 26, h), max(cols[0] - 40, 0):cols[-1] + 40] = True
            tile = fill_rows(rgb, low)
            tile = np.concatenate([tile, tile[:, ::-1]], 1)
        y = np.arange(h)
        near = np.clip((y - horizon) / max(bottom - horizon, 1), 0, 1.6)
        # 지평선 위는 한 덩어리로, 도로는 가까울수록 빠르게 흐른다
        self.speed = (900 if self.studio else 260) + 1900 * near ** 1.3
        self.tile = smear(tile, self.speed / FPS * 1.1)

        hull = under(solid)
        shadow = Image.new("L", size)
        deep = max(int((bottom - top) * .13), 12)
        ImageDraw.Draw(shadow).polygon([(x, v + 7) for x, v in hull] + [(x, v - deep) for x, v in reversed(hull)], fill=225)
        self.shadow = shadow.filter(ImageFilter.GaussianBlur(9))

        self.wheels = []
        for cx, cy, rx, ry in spec.get("wheels", []):
            cx, cy, rx, ry = (cx - box[0]) * scale, (cy - box[1]) * scale, rx * scale, ry * scale
            x0, y0, x1, y1 = int(cx - rx), int(cy - ry), int(cx + rx) + 2, int(cy + ry) + 2
            if x0 < 0 or y0 < 0 or x1 > w or y1 > h:
                continue
            yy, xx = np.mgrid[y0:y1, x0:x1]
            u, v = (xx - cx) / rx, (yy - cy) / ry
            r = np.hypot(u, v)
            edge = Image.fromarray((np.clip((1 - r) * 12, 0, 1) * 255).astype(np.uint8))
            self.wheels.append((rgb, cx, cy, rx, ry, u, v, edge, x0, y0))

    def spin(self, car, now):
        for rgb, cx, cy, rx, ry, u, v, edge, x0, y0 in self.wheels:
            total = np.zeros((*u.shape, 3), np.float32)
            for k in range(7):  # 셔터가 열린 동안 돈 만큼 겹쳐 흐리게
                a = -self.sign * (now * SPIN + k * .035)
                x = np.rint(cx + (u * np.cos(a) - v * np.sin(a)) * rx).astype(int).clip(0, rgb.shape[1] - 1)
                y = np.rint(cy + (u * np.sin(a) + v * np.cos(a)) * ry).astype(int).clip(0, rgb.shape[0] - 1)
                total += rgb[y, x]
            car.paste(Image.fromarray((total / 7).astype(np.uint8)), (x0, y0), edge)

    def frame(self, now, length):
        w, h = self.size
        shift = (np.arange(w)[None] + (self.sign * (now * self.speed))[:, None].astype(int)) % (2 * w)
        im = Image.fromarray(self.tile[np.arange(h)[:, None], shift])

        away = -self.enter * w * (1 - min(now / .8, 1)) ** 3 + 26 * np.sin(now * 1.1)
        if self.leave:
            away += 1.25 * w * max((now - (length - .45)) / .75, 0) ** 2
        dx = round(self.sign * away)
        dy = round(1.6 * np.sin(now * 17) + 1.2 * np.sin(now * 26))
        im.paste((4, 5, 9), (dx, 0), self.shadow)

        car = self.car.copy()
        self.spin(car, now)
        glow = Image.new("L", (w // 4, h // 4))  # 차체 위로 지나가는 가로등 빛
        x = (-self.sign * now * 330) % (w // 4 + 220) - 110
        ImageDraw.Draw(glow).polygon([(x, 0), (x + 34, 0), (x - 26, h // 4), (x - 60, h // 4)], fill=150 if self.studio else 60)
        glow = glow.filter(ImageFilter.GaussianBlur(9)).resize((w, h), Image.BILINEAR)
        car = ImageChops.add(car, ImageChops.multiply(car, Image.merge("RGB", (glow, glow, glow))))  # 검은 부분은 그대로 둔다
        im.paste(car, (dx, dy), self.mask)
        return im
