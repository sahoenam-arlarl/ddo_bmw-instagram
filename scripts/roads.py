"""위에서 내려다본 사고 상황 그림(SVG)을 만든다. content.json의 "scene"을 받아 render.py가 부른다.

좌표는 도로 중심이 (0, 0), x는 오른쪽, y는 아래쪽이다. 우측통행이라 아래에서 올라가는 차는 x > 0 쪽에 있다.
scene = {
  "base":    "roundabout" 2차로형 회전교차로 (안쪽 차로 반지름 160, 바깥 차로 240, 진입 차로 x = 42, 112)
             "cross"      편도 2차로 사거리 (차로 중심 40, 115, 교차로 안쪽은 -160~160)
             "road"       위아래로 뻗은 직선 도로 (차로 폭 80, 가운데가 중앙선)
  "lanes":   road의 편도 차로 수 (기본 2),  "center": road의 중앙선 "solid"(기본), "dashed", "none"
  "view":    [왼쪽, 위, 너비]  보여 줄 범위. 높이는 카드 비율에 맞춰 정해진다
  "paths":   [{"d": SVG 경로, "color": 색}]  차가 지나온 길과 갈 길. 끝에 화살표가 붙는다
  "cars":    [{"x", "y", "deg": 진행 방향(0 위, 90 오른쪽, 180 아래), "color", "label": "A", "blink": "left"나 "right"}]
  "signals": [{"x", "y", "state": "red"나 "yellow"나 "green"}]
  "walkers": [{"x", "y"}]
  "impact":  [x, y]  부딪힌 지점
  "labels":  [{"x", "y", "text"}]
}"""
import html

ROAD, GRASS, CURB, WHITE, YELLOW = "#43484F", "#A9C99A", "#DDE3E0", "#FFFFFF", "#FFC400"
WIDE = 3000  # 화면 밖까지 이어지는 길이


def rect(x, y, w, h, fill, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" {extra}/>'


def line(x1, y1, x2, y2, color=WHITE, width=5, dash=""):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}" {f"stroke-dasharray=\"{dash}\"" if dash else ""}/>'


def crosswalk(y, half):
    return "".join(rect(x, y, 14, 44, WHITE, 'opacity=".9"') for x in range(-half + 12, half - 12, 28))


def four(part):
    return "".join(f'<g transform="rotate({a})">{part}</g>' for a in (0, 90, 180, 270))


def roundabout(_):
    shape = f"M-154,{WIDE} L-154,400 Q-154,242 -183,218 L183,218 Q154,242 154,400 L154,{WIDE}Z"
    arm = f'<path d="{shape}" fill="{ROAD}" stroke="{CURB}" stroke-width="10"/>'
    marks = (line(0, 400, 0, WIDE, YELLOW, 6) + f'<path d="M-6,322 L6,322 L10,400 L-10,400Z" fill="{YELLOW}"/>'
             + line(77, 470, 77, WIDE, dash="34 26") + line(-77, 470, -77, WIDE, dash="34 26")
             + crosswalk(410, 154) + f'<path d="M20,300 Q90,288 146,246" fill="none" stroke="{WHITE}" stroke-width="9" stroke-dasharray="18 12"/>')
    ring = (f'<circle r="285" fill="{ROAD}"/><circle r="200" fill="none" stroke="{WHITE}" stroke-width="5" stroke-dasharray="34 26"/>'
            f'<circle r="120" fill="#C98F6B" stroke="{WHITE}" stroke-width="6"/><circle r="92" fill="{GRASS}" stroke="{CURB}" stroke-width="8"/>')
    return four(arm) + f'<circle r="285" fill="{ROAD}" stroke="{CURB}" stroke-width="10"/>' + four(f'<path d="{shape}" fill="{ROAD}"/>') + ring + four(marks)


def cross(_):
    arm = f'<path d="M-154,{WIDE} L-154,200 Q-154,154 -200,154 L200,154 Q154,154 154,200 L154,{WIDE}Z" fill="{ROAD}" stroke="{CURB}" stroke-width="10"/>'
    fill = f'<path d="M-154,{WIDE} L-154,200 Q-154,154 -200,154 L-200,0 L200,0 L200,154 Q154,154 154,200 L154,{WIDE}Z" fill="{ROAD}"/>'
    marks = (crosswalk(215, 154) + rect(6, 272, 144, 9, WHITE) + line(-4, 281, -4, WIDE, YELLOW) + line(4, 281, 4, WIDE, YELLOW)
             + line(77, 281, 77, WIDE, dash="34 26") + line(-77, 281, -77, WIDE, dash="34 26"))
    return four(arm) + four(fill) + four(marks)


def road(s):
    n = s.get("lanes", 2)
    half = 80 * n
    out = rect(-half - 12, -WIDE, 2 * half + 24, 2 * WIDE, ROAD, f'stroke="{CURB}" stroke-width="10"')
    out += line(-half, -WIDE, -half, WIDE) + line(half, -WIDE, half, WIDE)
    for i in range(1, n):
        out += line(80 * i, -WIDE, 80 * i, WIDE, dash="50 40") + line(-80 * i, -WIDE, -80 * i, WIDE, dash="50 40")
    center = s.get("center", "solid")
    if center == "dashed":
        out += line(0, -WIDE, 0, WIDE, YELLOW, 6, "50 40")
    elif center == "solid":
        out += line(-5, -WIDE, -5, WIDE, YELLOW) + line(5, -WIDE, 5, WIDE, YELLOW)
    return out


BASES = {"roundabout": roundabout, "cross": cross, "road": road}


def car(c):
    blink = "".join(f'<circle cx="{x}" cy="{y}" r="8" fill="#FF9D00" stroke="#fff" stroke-width="2.5"/>'
                    for x in ([-21] if c.get("blink") == "left" else [21] if c.get("blink") == "right" else []) for y in (-42, 42))
    wheels = "".join(rect(x, y, 8, 20, "#15181B", 'rx="3"') for x in (-28, 20) for y in (-34, 16))
    label = f'<circle r="17" fill="#fff"/><text y="9" font-size="26" text-anchor="middle" fill="{c["color"]}" transform="rotate({-c["deg"]})">{html.escape(c["label"])}</text>' if c.get("label") else ""
    return (f'<g transform="translate({c["x"]},{c["y"]}) rotate({c["deg"]})"><rect x="-27" y="-46" width="54" height="100" rx="16" fill="#000" opacity=".25"/>{wheels}'
            f'<rect x="-25" y="-50" width="50" height="100" rx="15" fill="{c["color"]}"/>'
            f'<path d="M-19,-22 Q0,-33 19,-22 L15,-8 L-15,-8Z M-15,25 L15,25 L18,36 Q0,42 -18,36Z" fill="#17222E"/>'
            f'<path d="M-21,-43 l11,-4 v6 l-10,5z M21,-43 l-11,-4 v6 l10,5z" fill="#FFF3B0"/>{rect(-19, 45, 11, 4, "#8E0F0F")}{rect(8, 45, 11, 4, "#8E0F0F")}{blink}{label}</g>')


def signal(s):
    lamp = {"red": "#FF3B30", "yellow": "#FFC400", "green": "#2FD06B"}
    on = "".join(f'<circle cx="{x}" r="12" fill="{lamp[k] if k == s["state"] else "#4A4F55"}"/>' for x, k in ((-32, "red"), (0, "yellow"), (32, "green")))
    return f'<g transform="translate({s["x"]},{s["y"]})"><rect x="-54" y="-21" width="108" height="42" rx="21" fill="#111" stroke="#fff" stroke-width="4"/>{on}</g>'


def walker(w):
    return (f'<g transform="translate({w["x"]},{w["y"]})"><circle r="26" fill="#fff"/><circle cy="-12" r="6" fill="#111"/>'
            '<path d="M0,-4 V7 M0,7 L-7,18 M0,7 L8,17 M-9,3 L0,-2 L9,4" stroke="#111" stroke-width="5" stroke-linecap="round" fill="none"/></g>')


def star(x, y):
    pts = "0,-40 9,-15 32,-27 19,-5 42,6 17,11 22,36 0,20 -20,37 -17,11 -42,8 -19,-5 -31,-28 -9,-15"
    return f'<g transform="translate({x},{y}) scale(.8)"><polygon points="{pts}" fill="#fff" stroke="#111" stroke-width="5" stroke-linejoin="round"/></g>'


def svg(scene, width, height):
    """카드에 그대로 넣을 <svg> 문자열."""
    x, y, w = scene.get("view", [-540, -320, 1080])
    out, defs = BASES[scene["base"]](scene), ""
    for i, p in enumerate(scene.get("paths", [])):
        defs += (f'<marker id="m{i}" viewBox="0 0 10 10" refX="4" refY="5" markerWidth="3.2" markerHeight="3.2" orient="auto">'
                 f'<path d="M0,0 L10,5 L0,10Z" fill="{p["color"]}"/></marker>')
        out += (f'<path d="{p["d"]}" fill="none" stroke="#fff" stroke-width="18" stroke-linecap="round" opacity=".9"/>'
                f'<path d="{p["d"]}" fill="none" stroke="{p["color"]}" stroke-width="11" stroke-linecap="round" marker-end="url(#m{i})"/>')
    out += "".join(map(car, scene.get("cars", []))) + "".join(map(signal, scene.get("signals", []))) + "".join(map(walker, scene.get("walkers", [])))
    if scene.get("impact"):
        out += star(*scene["impact"])
    for t in scene.get("labels", []):
        wide = len(t["text"]) * 25 + 34
        out += (f'<g transform="translate({t["x"]},{t["y"]})"><rect x="{-wide / 2}" y="-24" width="{wide}" height="48" rx="6" fill="#111"/>'
                f'<text y="10" font-size="29" text-anchor="middle" fill="#fff">{html.escape(t["text"])}</text></g>')
    return (f'<svg class="photo" xmlns="http://www.w3.org/2000/svg" style="height:{height}px;background:{GRASS};font-family:P;font-weight:900" '
            f'viewBox="{x} {y} {w} {w * height / width}"><defs>{defs}</defs>{out}</svg>')
