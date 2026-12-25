#!/usr/bin/env python3
"""사용법: python3 scripts/render.py drafts/YYYY-MM-DD
폴더의 content.json과 photos/를 읽어 1080x1350 JPEG 카드(01.jpg, 02.jpg ...)를 만든다."""
import html
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = pathlib.Path(sys.argv[1]).resolve()
DATA = json.loads((OUT / "content.json").read_text(encoding="utf-8"))
CHROME = shutil.which("google-chrome") or shutil.which("chromium") or "/opt/pw-browsers/chromium"
HANDLE = "또비 @ddo_bmw"


def E(s):
    return html.escape(str(s)).replace("\n", "<br>")


CSS = """
@font-face{font-family:P;font-weight:900;src:url(FONTS/Pretendard-Black.otf)}
@font-face{font-family:P;font-weight:700;src:url(FONTS/Pretendard-Bold.otf)}
@font-face{font-family:P;font-weight:500;src:url(FONTS/Pretendard-Medium.otf)}
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1080px;height:1350px;overflow:hidden}
body{font-family:P;font-weight:500;word-break:keep-all;background:var(--bg);color:var(--fg);display:flex;flex-direction:column}
.bar{height:124px;flex:none;background:#000;color:#fff;display:flex;align-items:center;padding:0 60px;font-size:40px;font-weight:700;letter-spacing:-.02em}
.bar span:last-child{margin-left:auto;font-size:32px;font-weight:500;letter-spacing:0}
.photo{width:1080px;flex:none;object-fit:cover;display:block}
.panel{flex:1;padding:44px 60px 40px;display:flex;flex-direction:column;min-height:0}
h1{font-size:122px;line-height:1.08;font-weight:900;letter-spacing:-.045em}
.sub{font-size:42px;line-height:1.4;margin-top:26px;font-weight:700;letter-spacing:-.02em}
h2{font-size:62px;line-height:1.16;font-weight:900;letter-spacing:-.04em}
.row{display:flex;justify-content:space-between;align-items:flex-end;margin-top:auto}
.num{font-weight:900;letter-spacing:-.05em;line-height:.86;white-space:nowrap;margin-left:-.03em}
.num small{font-size:50px;letter-spacing:-.03em;margin-left:10px}
.cap{font-size:29px;line-height:1.3;font-weight:700;margin-top:22px;width:400px}
dl{width:510px}
dl div{display:flex;padding:15px 0;border-top:3px solid currentColor;font-size:32px;line-height:1.3}
dt{width:138px;flex:none}dd{font-weight:700;letter-spacing:-.02em}
.spec h2{font-size:54px}
.spec dl{width:100%;margin-top:24px}
.spec dl div{padding:13px 0;font-size:35px;border-top-width:2px}
.spec dt{width:250px}
.price{display:flex;align-items:center;background:var(--fg);color:var(--bg);margin-top:auto;padding:20px 28px;font-weight:900}
.price span{font-size:34px;width:222px;flex:none}
.price b{font-size:46px;font-weight:900;letter-spacing:-.03em;line-height:1.15}
.price i{font-style:normal;font-size:28px;font-weight:700;display:block;letter-spacing:0;margin-top:4px}
.nophoto h2{font-size:92px;margin-top:40px}
.nophoto dl div{padding:26px 0}
.src{font-size:25px;margin-top:auto;padding-top:20px}
.cal{margin:auto 0}
.cal div{display:flex;align-items:center;padding:28px 0;border-top:3px solid #444}
.cal img{width:330px;height:206px;object-fit:cover;margin-right:40px}
.cal time{display:block;font-size:64px;font-weight:900;letter-spacing:-.05em;color:var(--ac);line-height:1.1;margin-bottom:12px}
.cal p{font-size:37px;line-height:1.35;font-weight:700;letter-spacing:-.02em}
.rank h2{font-size:54px}
.rank .per{font-size:30px;font-weight:700;margin-top:12px}
.rank ol{list-style:none;margin-top:22px;flex:1;display:flex;flex-direction:column}
.rank li{flex:1;display:flex;align-items:center;border-top:2px solid currentColor}
.rank .no{width:84px;flex:none;font-size:46px;font-weight:900;letter-spacing:-.04em}
.rank .nm{flex:1;font-size:40px;font-weight:700;letter-spacing:-.03em;line-height:1.12}
.rank .nm small{font-size:25px;font-weight:500;letter-spacing:0;margin-left:12px}
.rank .val{font-size:44px;font-weight:900;letter-spacing:-.03em;text-align:right;white-space:nowrap}
.rank .dif{width:200px;flex:none;font-size:28px;font-weight:700;text-align:right;white-space:nowrap}
.rank .top .no,.rank .top .nm,.rank .top .val{font-size:54px}
.rank .src{margin-top:0;padding-top:16px;line-height:1.35}
.follow h1{font-size:104px}
.follow.nophoto h1{font-size:122px;margin-top:140px}
.btn{align-self:flex-start;background:var(--fg);color:var(--bg);font-size:50px;font-weight:900;letter-spacing:-.02em;padding:24px 44px;margin-top:34px}
""".replace("FONTS", (ROOT / "fonts").as_uri())


def photo(c):
    path = OUT / "photos" / c["photo"]
    if not path.exists():
        sys.exit(f"사진이 없습니다: {path}")
    return path.as_uri()


def thumb(r):
    return f'<img src="{photo(r)}">' if r.get("photo") else ""


def body(c, i, n):
    right = DATA["date"] if i == 1 else f"{i} / {n}"
    bar = f'<div class="bar"><span>{HANDLE}</span><span>{E(right)}</span></div>'
    has_photo = bool(c.get("photo"))
    if c["type"] == "calendar":
        rows = "".join(f'<div>{thumb(r)}<span><time>{E(r["date"])}</time><p>{E(r["text"])}</p></span></div>' for r in c["rows"])
        return f'{bar}<div class="panel"><h2>{E(c["title"])}</h2><div class="cal">{rows}</div><p class="src">{E(c["source"])}</p></div>'
    if c["type"] == "rank":
        # rows: [순위, 이름, 보조 설명, 값, 증감]. 값이나 증감이 없으면 빈 문자열
        rows = "".join(f'<li class="{"top" if str(no) == "1" else ""}"><span class="no">{E(no)}</span><span class="nm">{E(name)}{f"<small>{E(sub)}</small>" if sub else ""}</span>'
                       f'<span class="val">{E(val)}</span>{f"<span class=dif>{E(dif)}</span>" if dif else ""}</li>' for no, name, sub, val, dif in c["rows"])
        return (f'{bar}<div class="panel rank"><h2>{E(c["title"])}</h2><p class="per">{E(c["period"])}</p><ol>{rows}</ol>'
                f'<p class="src">{E(c["source"])}</p></div>')
    if c["type"] == "follow":
        pic = f'<img class="photo" style="height:600px;object-position:{c.get("focus", "50% 50%")}" src="{photo(c)}">' if has_photo else ""
        return (f'{bar}{pic}<div class="panel follow{"" if has_photo else " nophoto"}"><h1>{E(c["title"])}</h1><p class="sub">{E(c["sub"])}</p>'
                f'<p class="btn">@ddo_bmw 팔로우</p><p class="src">{E(c["source"])}</p></div>')
    if c["type"] == "spec":
        pic = f'<img class="photo" style="height:300px;object-position:{c.get("focus", "50% 50%")}" src="{photo(c)}">' if has_photo else ""
        rows = "".join(f"<div><dt>{E(a)}</dt><dd>{E(b)}</dd></div>" for a, b in c["specs"])
        note = f'<i>{E(c["price_note"])}</i>' if c.get("price_note") else ""
        return (f'{bar}{pic}<div class="panel spec"><h2>{E(c["title"])}</h2><dl>{rows}</dl>'
                f'<div class="price"><span>가격</span><b>{E(c["price"])}{note}</b></div><p class="src">{E(c["source"])}</p></div>')
    height = 700 if c["type"] == "cover" else 608
    pic = f'<img class="photo" style="height:{height}px;object-position:{c.get("focus", "50% 50%")}" src="{photo(c)}">' if has_photo else ""
    if c["type"] == "cover":
        return f'{bar}{pic}<div class="panel"><h1>{E(c["title"])}</h1><p class="sub">{E(c["sub"])}</p><p class="src">{E(c["source"])}</p></div>'
    size = min(176, int(600 / max(len(c["number"]), 1)))
    rows = "".join(f"<div><dt>{E(a)}</dt><dd>{E(b)}</dd></div>" for a, b in c["facts"])
    return (f'{bar}{pic}<div class="panel{"" if has_photo else " nophoto"}"><h2>{E(c["title"])}</h2><div class="row"><div><div class="num" style="font-size:{size}px">{E(c["number"])}'
            f'<small>{E(c["unit"])}</small></div><p class="cap">{E(c["caption"])}</p></div><dl>{rows}</dl></div><p class="src">{E(c["source"])}</p></div>')


def follow_card():
    """모든 게시물의 마지막 장. 표지 색과 사진을 이어받고, 사고 편에는 사진을 넣지 않는다."""
    cover = DATA["cards"][0]
    card = {"type": "follow", "bg": cover["bg"], "fg": cover["fg"], "source": "",
            "title": "매일 아침,\n새로운 자동차 소식",
            "sub": "이런 정보가 궁금하다면\n팔로우하고 매일 받아보세요"}
    if cover.get("photo") and DATA.get("kind") != "accident":
        credit = re.search(r"사진 .*", cover["source"])
        card.update(photo=cover["photo"], focus=cover.get("focus", "50% 50%"), source=credit.group() if credit else cover["source"])
    return card


cards = DATA["cards"] + [follow_card()]
if len(cards) > 10:
    sys.exit(f"팔로우 안내를 포함해 {len(cards)}장입니다. 인스타그램 한도는 10장이니 content.json을 9장 이하로 줄이세요.")
with tempfile.TemporaryDirectory() as t:
    for i, c in enumerate(cards, 1):
        page, png = pathlib.Path(t, "p.html"), pathlib.Path(t, "p.png")
        page.write_text(f'<!doctype html><meta charset="utf-8"><style>{CSS}body{{--bg:{c["bg"]};--fg:{c["fg"]};--ac:{c.get("accent", c["fg"])}}}</style>{body(c, i, len(cards))}', encoding="utf-8")
        subprocess.run([CHROME, "--headless", "--no-sandbox", "--hide-scrollbars", "--allow-file-access-from-files",
                        "--window-size=1080,1350", "--virtual-time-budget=2000", f"--screenshot={png}", page.as_uri()],
                       check=True, stderr=subprocess.DEVNULL)
        Image.open(png).convert("RGB").crop((0, 0, 1080, 1350)).save(OUT / f"{i:02d}.jpg", quality=93)
        print(OUT / f"{i:02d}.jpg")
