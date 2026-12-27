#!/usr/bin/env python3
"""사용법: python3 scripts/reel.py posts/YYYY-MM-DD 결과.mp4
카드뉴스의 content.json과 photos/로 1080x1920 세로 영상을 만든다. (Chrome, Pillow, numpy, ffmpeg 필요)
차가 움직이는 장면은 drive.py 맨 위의 두 가지가 있을 때만 들어간다.

표지(cover), 소식(car), 제원(spec), 글 목록(list), 사고 그림(case), 순위(rank)를 장면으로 쓰고 팔로우 안내로 끝낸다.
릴스와 쇼츠의 버튼과 설명이 덮는 아래쪽과 오른쪽에는 글을 두지 않는다."""
import html
import json
import multiprocessing
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

import roads
from drive import Drive

ROOT = Path(__file__).resolve().parent.parent
CHROME = shutil.which("google-chrome") or shutil.which("chromium") or "/opt/pw-browsers/chromium"
HANDLE = "또비 @ddo_bmw"
W, H, FPS = 1080, 1920, 30
PHOTO_TOP = 230
SECONDS = {"cover": 3.0, "car": 3.8, "spec": 5.0, "list": 5.5, "case": 6.5, "rank": 8.0, "follow": 3.2}
PHOTO_HEIGHT = {"cover": 760, "car": 760, "spec": 440, "case": 620, "follow": 700}
SLIDE = .3  # 다음 장면이 올라오는 시간(초)

CSS = """
@font-face{font-family:P;font-weight:900;src:url(FONTS/Pretendard-Black.otf)}
@font-face{font-family:P;font-weight:700;src:url(FONTS/Pretendard-Bold.otf)}
@font-face{font-family:P;font-weight:500;src:url(FONTS/Pretendard-Medium.otf)}
*{box-sizing:border-box;margin:0;padding:0}
body{width:1080px;font-family:P;font-weight:700;word-break:keep-all;letter-spacing:-.02em;color:var(--fg);background:transparent}
section{position:relative;width:1080px;height:1920px;overflow:hidden}
section>div{position:absolute;left:60px;width:890px;display:flex;flex-direction:column}
section>div>*{flex:none}
section>.bar{left:0;top:0;width:1080px;height:230px;background:#000;color:#fff;flex-direction:row;align-items:flex-end;padding:0 60px 32px;font-size:46px}
.bar span:last-child{margin-left:auto;font-size:34px;font-weight:500;letter-spacing:0}
h1{font-size:124px;line-height:1.1;font-weight:900;letter-spacing:-.045em}
h2{font-size:80px;line-height:1.16;font-weight:900;letter-spacing:-.04em}
.sub{font-size:48px;line-height:1.4}
.num{font-size:210px;font-weight:900;letter-spacing:-.05em;line-height:.9;white-space:nowrap}
.num small{font-size:68px;letter-spacing:-.03em;margin-left:12px}
.cap{font-size:42px;line-height:1.35;margin-top:22px}
.row{display:flex;padding:19px 0;border-top:3px solid currentColor;font-size:42px;line-height:1.28}
.row span{width:270px;flex:none;font-weight:500}
.item{padding:24px 0;border-top:3px solid currentColor;font-size:50px;line-height:1.28;font-weight:900}
.item span{display:block;font-size:36px;line-height:1.4;font-weight:500;margin-top:8px}
.ratio{display:flex;color:#fff;font-weight:900}
.ratio div{padding:12px 22px 14px;min-width:215px;white-space:nowrap;font-size:32px}
.ratio b{display:block;font-size:84px;line-height:1;letter-spacing:-.03em}
.per{font-size:32px}
.rank{display:flex;align-items:center;border-top:2px solid currentColor;padding-top:14px;font-size:46px;letter-spacing:-.03em;white-space:nowrap}
.rank i{font-style:normal;font-weight:900;width:80px;flex:none}
.rank small{font-size:26px;font-weight:500;margin-left:10px;letter-spacing:0}
.rank b{margin-left:auto;font-weight:900}
.rank em{font-style:normal;font-size:28px;width:165px;flex:none;text-align:right}
.price{background:var(--fg);color:var(--bg);padding:24px 30px;font-size:62px;line-height:1.15;font-weight:900;letter-spacing:-.03em}
.price span{font-size:32px;display:block;font-weight:700;letter-spacing:0;margin-top:8px;line-height:1.35}
.btn{align-self:flex-start;background:var(--fg);color:var(--bg);font-size:56px;font-weight:900;padding:26px 48px}
.src{font-size:28px;font-weight:500;letter-spacing:0}
""".replace("FONTS", (ROOT / "fonts").as_uri())

# 넘치는 글은 상자(폭과 data-max 높이)에 들어갈 때까지 줄인다
FIT = """
document.fonts.ready.then(()=>{for(const b of document.querySelectorAll('[data-max]')){
  let z=1;while(z>.4&&(b.scrollHeight>+b.dataset.max||[...b.querySelectorAll('*'),b].some(e=>e.scrollWidth>e.clientWidth+1&&getComputedStyle(e).display!='inline'))){z-=.02;
    for(const e of [b,...b.querySelectorAll('*')]){e.dataset.s??=parseFloat(getComputedStyle(e).fontSize);e.style.fontSize=e.dataset.s*z+'px'}}}})
"""


def E(s):
    return html.escape(str(s)).replace("\n", "<br>")


def block(top, height, inner):
    return f'<div style="top:{top}px" data-max="{height}">{inner}</div>'


def layers(c, photo):
    """장면에 차례로 나타나는 글 묶음. 위에서부터 [HTML, 나타나는 시각(초)]."""
    kind = c["type"]
    top = PHOTO_TOP + PHOTO_HEIGHT[kind] + 46 if photo else 300
    src = [(block(1560, 90, f'<p class="src">{E(c["source"])}</p>'), 0)] if c.get("source") else []
    if kind == "cover":
        return [(block(top, 290, f'<h1>{E(c["title"])}</h1>'), 0), (block(top + 310, 180, f'<p class="sub">{E(c["sub"])}</p>'), .35)] + src
    if kind == "car":
        gap = 0 if photo else 160
        return [(block(top, 200 + gap, f'<h2{"" if photo else " style=font-size:112px"}>{E(c["title"])}</h2>'), .1),
                (block(top + 226 + gap * 2, 290 + gap, f'<div class="num">{E(c["number"])}<small>{E(c["unit"])}</small></div><p class="cap">{E(c["caption"])}</p>'), .45)] + src
    if kind == "spec":
        rows = [r for r in c["specs"] if r[1] != "미공개"][:4 if photo else 6]
        made = [(block(top, 90, f'<h2 style="font-size:66px">{E(c["title"])}</h2>'), .1)]
        step = 96 if photo else 118
        for i, (a, b) in enumerate(rows):
            made.append((block(top + 112 + i * step, step, f'<div class="row"><span>{E(a)}</span><b>{E(b)}</b></div>'), .3 + i * .16))
        price = "가격 미공개" if c["price"] == "미공개" else c["price"]
        note = f'<span>{E(c["price_note"])}</span>' if c.get("price_note") else ""
        made.append((block(top + 132 + len(rows) * step, 230, f'<div class="price">{E(price)}{note}</div>'), .5 + len(rows) * .16))
        return made + src
    if kind == "list":
        made = [(block(300, 230, f'<h2 style="font-size:96px">{E(c["title"])}</h2>'), .1)]
        rows = c["rows"][:5]
        step = 980 // max(len(rows), 4)
        for i, (a, b) in enumerate(rows):
            made.append((block(560 + i * step, step, f'<div class="item">{E(a)}<span>{E(b)}</span></div>'), .3 + i * .2))
        return made + src
    if kind == "case":
        made = [(block(top, 160, f'<h2 style="font-size:66px">{E(c["title"])}</h2>'), .1)]
        below = top + 180
        if c.get("ratio"):
            bars = "".join(f'<div style="background:{color};flex:{share}">{E(who)}<b>{share}%</b></div>' for who, share, color in c["ratio"])
            made.append((block(below, 160, f'<div class="ratio">{bars}</div>'), .6))
            below += 185
        return made + [(block(below, 1540 - below, f'<p style="font-size:42px;line-height:1.42">{E(c["text"])}</p>'), 1.0)] + src
    if kind == "rank":  # 아래 순위부터 차례로 나와 마지막에 가장 높은 순위가 보인다
        made = [(block(280, 90, f'<h2 style="font-size:72px">{E(c["title"])}</h2>'), .1), (block(385, 50, f'<p class="per">{E(c["period"])}</p>'), .1)]
        step = 1080 // max(len(c["rows"]), 8)
        for i, (no, name, sub, val, dif) in enumerate(c["rows"]):
            row = f'<div class="rank"><i>{E(no)}</i><span>{E(name)}<small>{E(sub)}</small></span><b>{E(val)}</b>{f"<em>{E(dif)}</em>" if dif else ""}</div>'
            made.append((block(460 + i * step, step - 6, row), .5 + (len(c["rows"]) - 1 - i) * .32))
        return made + src
    return [(block(top, 240, f'<h1 style="font-size:104px">{E(c["title"])}</h1>'), .1),
            (block(top + 262, 150, f'<p class="sub">{E(c["sub"])}</p>'), .35),
            (block(top + 430, 130, '<p class="btn">@ddo_bmw 팔로우</p>'), .6)] + src


def storyboard(data):
    """영상에 쓸 장면. 영상으로 만들지 않는 편이면 빈 목록."""
    if data.get("kind") == "accident":
        return []
    scenes = [c for c in data["cards"] if c["type"] in ("cover", "car", "spec", "list", "case", "rank")]
    if len(scenes) < 2 or scenes[0]["type"] != "cover":
        return []
    cover = scenes[0]
    credit = re.search(r"사진 .*", cover.get("source", "")) if cover.get("photo") else None
    follow = {"type": "follow", "bg": cover["bg"], "fg": cover["fg"], "title": "매일 아침,\n새로운 자동차 소식",
              "sub": "궁금하다면 팔로우하고\n매일 받아보세요", "source": credit.group() if credit else ""}
    follow.update({k: v for k, v in data.get("follow", {}).items() if k in ("title", "sub")})
    if cover.get("photo"):
        follow.update(photo=cover["photo"], focus=cover.get("focus", "50% 50%"))
    return scenes + [follow]


def draw_scene(card, height, tmp):
    """사고 상황 그림을 사진처럼 쓸 수 있는 이미지로 만든다. 카드에서 보이던 범위가 잘리지 않게 필요하면 넓힌다."""
    x, y, wide = card["scene"].get("view", [-540, -320, 1080])
    shown = wide * (700 if card["type"] == "cover" else card.get("height", 640)) / W
    full = max(wide, shown * W / height * 1.1)  # 1.1은 확대할 때 잘리는 만큼
    scene = {**card["scene"], "view": [x - (full - wide) / 2, y - (full * height / W - shown) / 2, full]}
    page, png = tmp / "s.html", tmp / "s.png"
    w, h = round(W * 1.12), round(height * 1.12)
    page.write_text(f'<!doctype html><meta charset="utf-8"><style>{CSS}body{{width:{w}px}}svg{{display:block;width:{w}px}}</style>{roads.svg(scene, w, h)}', encoding="utf-8")
    subprocess.run([CHROME, "--headless", "--no-sandbox", "--hide-scrollbars", "--allow-file-access-from-files", f"--window-size={w},{h}",
                    "--virtual-time-budget=2000", f"--screenshot={png}", page.as_uri()], check=True, stderr=subprocess.DEVNULL)
    return Image.open(png).convert("RGB")


def shoot(sections, colors, tmp):
    """투명한 배경 위 글 묶음을 한 번에 찍어 [(그림, x, y)]로 돌려준다."""
    page, png = tmp / "p.html", tmp / "p.png"
    page.write_text(f'<!doctype html><meta charset="utf-8"><style>{CSS}body{{{colors}}}</style>'
                    + "".join(f"<section>{s}</section>" for s in sections) + f"<script>{FIT}</script>", encoding="utf-8")
    height = H * len(sections)
    subprocess.run([CHROME, "--headless", "--no-sandbox", "--hide-scrollbars", "--allow-file-access-from-files",
                    "--default-background-color=00000000", f"--window-size={W},{height}", "--virtual-time-budget=3000",
                    f"--screenshot={png}", page.as_uri()], check=True, stderr=subprocess.DEVNULL)
    sheet = Image.open(png).convert("RGBA")
    if sheet.size != (W, height):
        sys.exit(f"화면을 찍은 크기가 다릅니다: {sheet.size}")
    out = []
    for i in range(len(sections)):
        layer = sheet.crop((0, i * H, W, (i + 1) * H))
        x0, y0, x1, y1 = layer.getbbox() or (0, 0, 1, 1)
        out.append((layer.crop((x0, y0, x1, y1)), x0, y0))
    return out


def crop_box(im, focus, height):
    """화면 비율에 맞춰 원본에서 잘라 쓸 영역."""
    fx, fy = (float(v.strip("%")) / 100 for v in focus.split())
    scale = max(W / im.width, height / im.height)
    w, h = min(W / scale, im.width), min(height / scale, im.height)
    x, y = (im.width - w) * fx, (im.height - h) * fy
    return x, y, x + w, y + h


def ease(p):
    p = min(max(p, 0), 1)
    return 1 - (1 - p) ** 3


class Scene:
    def __init__(self, card, data, folder, bar, tmp, index):
        self.length = SECONDS[card["type"]]
        self.zoom_in = index % 2 == 0
        self.photo = self.drive = None
        if card.get("photo"):
            self.height = PHOTO_HEIGHT[card["type"]]
            path = folder / "photos" / card["photo"]
            photo = Image.open(path).convert("RGB")
            box = crop_box(photo, card.get("focus", "50% 50%"), self.height)
            spec, mask = data.get("drive", {}).get(card["photo"]), path.with_suffix(".mask.png")
            if spec and mask.exists():
                self.drive = Drive(photo, Image.open(mask), spec, box, (W, self.height), .35 if index == 0 else .9, card["type"] != "follow")
            else:  # 확대 여유를 둔 크기로 잘라 둔다
                self.photo = photo.resize((round(W * 1.12), round(self.height * 1.12)), Image.LANCZOS, box=box)
        elif card.get("scene"):
            self.height = PHOTO_HEIGHT[card["type"]]
            self.photo = draw_scene(card, self.height, tmp)
        if self.drive:
            card = {**card, "source": f'{card.get("source", "")} · 사진으로 만든 연출 영상'.strip(" ·")}
        parts = layers(card, self.photo or self.drive)
        shots = shoot([p[0] for p in parts], f'--bg:{card["bg"]};--fg:{card["fg"]}', tmp)
        self.layers = [(*shot, 0 if index == 0 else part[1]) for shot, part in zip(shots, parts)]
        self.base = Image.new("RGB", (W, H), card["bg"])
        self.base.paste(bar, (0, 0))

    def frame(self, now):
        im = self.base.copy()
        if self.drive:
            im.paste(self.drive.frame(now, self.length), (0, PHOTO_TOP))
        elif self.photo:
            p = min(now / (self.length + SLIDE), 1)
            zoom = 1 + .1 * (p if self.zoom_in else 1 - p)
            pw, ph = self.photo.size
            w, h = pw / zoom, ph / zoom
            x, y = max(pw - w, 0) / 2, max(ph - h, 0) / 2
            box = (x, y, min(x + w, pw), min(y + h, ph))
            im.paste(self.photo.resize((W, self.height), Image.BICUBIC, box=box), (0, PHOTO_TOP))
        for layer, x, y, delay in self.layers:
            p = ease((now - delay) / .45) if delay else 1  # 0초 글은 처음부터 보인다 (첫 화면이 비지 않게)
            if p <= 0:
                continue
            mask = layer.getchannel("A")
            im.paste(layer, (x, y + round(70 * (1 - p))), mask if p == 1 else mask.point(lambda a: int(a * p)))
        return im


def draw(job):
    """영상의 한 장면 한 순간. job은 (장면 번호, 장면 안에서의 시각)."""
    i, now = job
    im = SCENES[i].frame(now)
    left = SCENES[i].length - now
    if left < SLIDE and i + 1 < len(SCENES):  # 다음 장면이 아래에서 덮으며 올라온다
        y = round(PHOTO_TOP + (H - PHOTO_TOP) * (1 - ease(1 - left / SLIDE)))
        im.paste(SCENES[i + 1].frame(0).crop((0, PHOTO_TOP, W, PHOTO_TOP + H - y)), (0, y))
    return im.tobytes()


def render(folder, out):
    data = json.loads((folder / "content.json").read_text(encoding="utf-8"))
    cards = storyboard(data)
    if not cards:
        return False
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        bar = shoot([f'<div class="bar"><span>{HANDLE}</span><span>{E(data["date"])}</span></div>'], "", tmp)[0][0].convert("RGB")
        global SCENES  # 프로세스를 나누기 전에 채워 두면 복사 없이 함께 쓴다
        SCENES = scenes = [Scene(c, data, folder, bar, tmp, i) for i, c in enumerate(cards)]
        total = sum(s.length for s in scenes)
        enc = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
             "-stream_loop", "-1", "-i", str(ROOT / "assets" / "bgm.m4a"), "-t", f"{total:.3f}",
             "-af", f"afade=t=out:st={total - 1.5:.3f}:d=1.5",
             "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
             "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-maxrate", "12M", "-bufsize", "24M", "-g", str(FPS * 2), "-flags", "+cgop",
             "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
        jobs, start = [], 0.0
        for i, scene in enumerate(scenes):
            jobs += [(i, f / FPS - start) for f in range(round(start * FPS), round((start + scene.length) * FPS))]
            start += scene.length
        with multiprocessing.get_context("fork").Pool() as pool:
            for raw in pool.imap(draw, jobs, chunksize=4):
                enc.stdin.write(raw)
        enc.stdin.close()
        if enc.wait():
            sys.exit("영상 인코딩에 실패했습니다.")
    print(f"{out}: {len(scenes)}장면, {total:.1f}초")
    return True


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    if not render(Path(sys.argv[1]).resolve(), Path(sys.argv[2])):
        print("이 편은 영상으로 만들지 않습니다.")
