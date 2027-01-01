"""오늘(한국시간) 카드를 캐러셀로 발행한다. posted.json이 있는 폴더는 건너뛴다.

posts/YYYY-MM-DD/       매일 아침 편. 푸시하면 바로 발행한다
posts/YYYY-MM-DD-HHMM/  추가 편. 그 시각이 되기 전에는 발행하지 않는다
"""
import csv
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ig import ApiError, call, find_account


def wait(base, container):
    for _ in range(30):
        status = call(base, f"{container}?fields=status_code")["status_code"]
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            sys.exit(f"이미지 처리 실패: {container} {status}")
        time.sleep(10)
    sys.exit(f"이미지 처리 시간 초과: {container}")


def publish(folder, base, uid, raw):
    images = sorted(folder.glob("[0-9][0-9].jpg"))
    if not 2 <= len(images) <= 10:
        sys.exit(f"{folder}: 이미지는 2~10장이어야 합니다 (현재 {len(images)}장)")
    children = [call(base, f"{uid}/media", image_url=f"{raw}/{p.as_posix()}", is_carousel_item="true")["id"] for p in images]
    for c in children:
        wait(base, c)
    caption = (folder / "caption.txt").read_text(encoding="utf-8").strip()
    parent = call(base, f"{uid}/media", media_type="CAROUSEL", children=",".join(children), caption=caption)["id"]
    wait(base, parent)
    try:
        posted = {"id": call(base, f"{uid}/media_publish", creation_id=parent)["id"]}
    except Exception as e:  # 실제로는 올라갔을 수 있어, 사람이 확인할 때까지 다시 시도하지 않는다
        (folder / "hold.txt").write_text("인스타그램에 올라갔는지 확인한 뒤, 올라가지 않았으면 이 파일을 지우고 다시 실행하세요.\n", encoding="utf-8")
        raise ApiError(f"발행 요청의 결과를 확인하지 못했습니다: {e}") from None
    done = folder / "posted.json"
    done.write_text(json.dumps(posted))  # 중복 발행을 막기 위해 가장 먼저 기록한다
    try:
        posted["permalink"] = call(base, f"{posted['id']}?fields=permalink")["permalink"]
        done.write_text(json.dumps(posted))
    except (ApiError, KeyError) as e:
        print("게시물 주소 확인 실패:", e)
    print("발행 완료:", folder, posted)


def write_history():
    """카드나 영상으로 발행한 모든 편을 적는다. 주제가 겹치지 않게 고를 때 쓴다."""
    def read(path):
        return json.loads(path.read_text()) if path.exists() else {}

    rows = []
    for folder in sorted(p for p in Path("posts").iterdir() if p.is_dir()):
        posted, video = read(folder / "posted.json"), read(folder / "video.json")
        if not posted and not video:
            continue
        spec = json.loads((folder / "content.json").read_text(encoding="utf-8"))
        cars = " / ".join(c.get("short", c["title"]).replace("\n", " ") for c in spec.get("cards", []) if c["type"] == "car")
        rows.append([folder.name, spec.get("kind", "news"), spec.get("topic", ""), cars, posted.get("id", ""), posted.get("permalink", ""),
                     video.get("instagram", {}).get("url", ""), video.get("youtube", {}).get("url", "")])
    Path("data").mkdir(exist_ok=True)
    with open("data/history.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["date", "kind", "topic", "cars", "media_id", "permalink", "reel", "shorts"])
        w.writerows(rows)


def due_folders(now, scheduled):
    """지금 발행할 폴더. 예약 실행에서는 시각이 붙은 폴더만 본다."""
    day = now.date().isoformat()
    due = []
    for folder in sorted(Path("posts").glob(f"{day}*")):
        slot = re.fullmatch(re.escape(day) + r"(?:-([0-2]\d[0-5]\d))?", folder.name)
        if not slot or not (folder / "caption.txt").exists():
            continue
        if (folder / "posted.json").exists():
            print(f"{folder}: 이미 발행했습니다.")
        elif (folder / "hold.txt").exists():
            print(f"{folder}: 확인이 필요해 멈춰 있습니다 (hold.txt).")
        elif slot[1] and now.strftime("%H%M") < slot[1]:
            print(f"{folder}: 아직 발행 시각이 아닙니다.")
        elif slot[1] or not scheduled:
            due.append(folder)
    return due


def main():
    now = datetime.now(timezone(timedelta(hours=9)))  # 한국시간
    due = due_folders(now, os.environ.get("GITHUB_EVENT_NAME") == "schedule")
    if not due:
        print("지금 발행할 카드가 없습니다.")
        return
    base, uid = find_account()
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    raw = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{sha}"
    posted, errors = [], []
    for folder in due:  # 한 편이 실패해도 나머지는 발행한다
        try:
            publish(folder, base, uid, raw)
        except (ApiError, OSError, KeyError, SystemExit) as e:
            errors.append(f"{folder}: {e}")
        if (folder / "posted.json").exists():
            posted.append(folder.as_posix())
    if posted:
        if os.environ.get("GITHUB_OUTPUT"):  # 텔레그램 알림이 이번 실행의 발행을 알아보는 값
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                f.write(f"folder={' '.join(posted)}\n")
        write_history()
    if errors:
        sys.exit("\n".join(errors))


if __name__ == "__main__":
    main()
