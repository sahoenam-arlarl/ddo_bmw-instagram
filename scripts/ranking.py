#!/usr/bin/env python3
"""판매 순위 편의 content.json을 만든다. 사용법: python3 scripts/ranking.py drafts/2026-12-30-1000

폴더의 ranking.json을 읽는다. rows는 [이름, 보조 설명, 이번 수치, 이전 수치] 목록이며,
수치가 있으면 많은 순으로 정렬하고 증감을 계산한다. 수치 없이 순서만 공개된 자료는
이번 수치를 null로, 이전 수치 자리에 표시할 문구를 적고 원래 순서대로 둔다."""
import json
import pathlib
import sys

out = pathlib.Path(sys.argv[1])
spec = json.loads((out / "ranking.json").read_text(encoding="utf-8"))
rows = spec["rows"]
if rows[0][2] is not None:
    if any(r[2] is None for r in rows):
        sys.exit("수치가 빠진 행이 있습니다.")
    rows = sorted(rows, key=lambda r: -r[2])
rows = rows[:spec.get("top", 20)]


def change(cur, prev):
    if cur is None or isinstance(prev, str):
        return prev or ""
    if prev is None:
        return ""
    diff = cur - prev
    return "변동 없음" if diff == 0 else f"{'▲' if diff > 0 else '▼'} {abs(diff):,}"


cards = [dict(spec["cover"], type="cover")]
table, rank = [], 0
for i, (name, sub, cur, prev) in enumerate(rows, 1):
    if cur is None or i == 1 or cur != rows[i - 2][2]:  # 수치가 같으면 같은 순위
        rank = i
    table.append([rank, name, sub, "" if cur is None else f"{cur:,}", change(cur, prev)])
for start in range(0, len(table), 10):
    part = table[start:start + 10]
    cards.append({"type": "rank", "bg": spec["cover"]["bg"], "fg": spec["cover"]["fg"],
                  "title": f"{spec['title']} {start + 1}~{start + len(part)}위",
                  "period": spec["period"], "rows": part, "source": spec["source"]})
content = {"name": "또비 ddo_bmw", "date": spec["date"], "kind": "ranking", "topic": spec["topic"], "cards": cards}
if spec.get("drive"):  # 영상에서 차를 달리게 하는 정보. scripts/drive.py 참고
    content["drive"] = spec["drive"]
(out / "content.json").write_text(json.dumps(content, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
for row in table:
    print(*row, sep="\t")
