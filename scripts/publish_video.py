"""오늘(한국시간) 편을 세로 영상으로 만들어 릴스와 쇼츠에 올린다.

posts/YYYY-MM-DD/       매일 아침 편. 푸시하면 바로 올린다
posts/YYYY-MM-DD-HHMM/  추가 편. 그 시각이 되기 전에는 올리지 않는다
content.json에 video가 있으면 영상을 새로 만들지 않고 폴더에 든 그 파일을 올린다

python3 scripts/publish_video.py          발행. 결과를 각 폴더의 video.json에 적고, 이미 올린 곳은 건너뛴다
python3 scripts/publish_video.py --check  가장 최근 편으로 영상을 만들어 인스타그램이 받아들이는지만 본다. 발행하지 않는다
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import youtube
from ig import TOKEN, ApiError, call, find_account
from publish import wait, write_history
from reel import render, storyboard


def reel_container(base, uid, video, caption):
    """영상 파일을 인스타그램에 올려 둔다. 발행 전 상태이고, 발행하지 않으면 하루 뒤 사라진다."""
    made = call(base, f"{uid}/media", media_type="REELS", upload_type="resumable", caption=caption, share_to_feed="true", thumb_offset="1500")
    data = video.read_bytes()
    req = urllib.request.Request(made["uri"], data=data, headers={"Authorization": f"OAuth {TOKEN}", "offset": "0", "file_size": str(len(data)),
                                                                  "Content-Type": "application/octet-stream"})
    try:
        urllib.request.urlopen(req, timeout=300).read()
    except urllib.error.HTTPError as e:
        raise ApiError(f"영상 올리기: {e.code} {e.read().decode(errors='replace').replace(TOKEN, '***')[:500]}") from None
    wait(base, made["id"])
    return made["id"]


def upload_reel(base, uid, video, caption):
    """인스타그램이 영상을 가끔 처리하지 못해 세 번까지 올린다. 발행 전이라 겹쳐 올라가지 않는다."""
    for pause in (30, 60, None):
        try:
            return reel_container(base, uid, video, caption)
        except (ApiError, OSError, SystemExit) as e:
            if pause is None:
                raise
            print(f"인스타그램 영상 올리기 실패, {pause}초 뒤 다시 시도: {e}")
            time.sleep(pause)


def to_instagram(video, caption, save):
    base, uid = find_account()
    container = upload_reel(base, uid, video, caption)
    save({"unknown": "발행 요청을 보냈으나 결과를 확인하지 못했습니다. 인스타그램을 확인하고, 올라가지 않았으면 이 항목을 지우세요."})
    posted = {"id": call(base, f"{uid}/media_publish", creation_id=container)["id"]}
    save(posted)
    try:
        save({**posted, "url": call(base, f"{posted['id']}?fields=permalink")["permalink"]})
    except (ApiError, KeyError) as e:
        print("릴스 주소 확인 실패:", e)


def to_youtube(video, caption, spec, save):
    tags = re.findall(r"#(\S+)", caption)
    short = spec.get("shorts", True)
    title = spec["title"] if "video" in spec else spec["cards"][0]["title"].replace("\n", " ")
    moving = any(card.get("photo") in spec.get("drive", {}) for card in spec.get("cards", []))
    save({"unknown": "올리는 중 멈췄습니다. 유튜브를 확인하고, 올라가지 않았으면 이 항목을 지우세요."})
    try:
        save(youtube.upload(video, f"{title} #Shorts" if short else title, caption, tags, moving, short))
    except youtube.YouTubeError:  # 유튜브가 거절한 것이 확실하니 다음에 다시 올린다
        save(None)
        raise


def check():
    folder = max(p.parent for p in Path("posts").glob("????-??-??/video.json"))
    with tempfile.TemporaryDirectory() as t:
        video = Path(t, "video.mp4")
        if not render(folder, video):
            sys.exit(f"{folder}: 영상으로 만들지 않는 편입니다.")
        base, uid = find_account()
        upload_reel(base, uid, video, "연결 시험")
    print("인스타그램이 영상을 받아들였습니다. 발행은 하지 않았습니다.")
    if youtube.ready():
        youtube.connect()
        print(f"유튜브: {youtube.HANDLE} 채널 연결 정상")
    else:
        print("유튜브: 아직 연결 전입니다.")


def publish(folder):
    """한 편을 올리고 (새로 올렸는지, 오류 목록)을 돌려준다."""
    record = folder / "video.json"
    done = json.loads(record.read_text()) if record.exists() else {}
    spec = json.loads((folder / "content.json").read_text(encoding="utf-8"))
    todo = [name for name in spec.get("to", ("instagram", "youtube")) if name not in done]
    if not todo or not ("video" in spec or storyboard(spec)):
        print(f"{folder}: 올릴 영상이 없습니다.")
        return False, []
    caption = (folder / "caption.txt").read_text(encoding="utf-8").strip()
    errors = []
    with tempfile.TemporaryDirectory() as t:
        if "video" in spec:
            video = folder / spec["video"]
        else:
            video = Path(t, "video.mp4")
            render(folder, video)
        for name in todo:  # 한 곳이 실패해도 다른 곳에는 올린다
            def save(result, name=name):
                done[name] = result
                if result is None:
                    del done[name]
                record.write_text(json.dumps(done, ensure_ascii=False))
            try:
                if name == "instagram":
                    to_instagram(video, caption, save)
                else:
                    to_youtube(video, caption, spec, save)
            except (ApiError, youtube.YouTubeError, OSError, KeyError, SystemExit) as e:
                errors.append(f"{folder} {name}: {e}")
    print(folder, "영상 발행 결과:", done)
    return any("id" in done.get(name, {}) for name in todo), errors


def due_folders(now):
    day = now.date().isoformat()
    due = []
    for folder in sorted(Path("posts").glob(f"{day}*")):
        slot = re.fullmatch(re.escape(day) + r"(?:-([0-2]\d[0-5]\d))?", folder.name)
        if not slot or not (folder / "caption.txt").exists():
            continue
        if slot[1] and now.strftime("%H%M") < slot[1]:
            print(f"{folder}: 아직 발행 시각이 아닙니다.")
        else:
            due.append(folder)
    return due


def main():
    if not youtube.ready():  # 릴스와 쇼츠는 함께 올린다
        print("유튜브가 아직 연결되지 않아 영상을 올리지 않습니다.")
        return
    posted, errors = [], []
    for folder in due_folders(datetime.now(timezone(timedelta(hours=9)))):  # 한국시간
        try:
            new, failed = publish(folder)
        except (OSError, KeyError, ValueError, SystemExit, subprocess.CalledProcessError) as e:  # 영상을 만들지 못해도 다음 편은 올린다
            new, failed = False, [f"{folder} 영상 만들기: {type(e).__name__} {e}"]
        if new:
            posted.append(folder.as_posix())
        errors += failed
    write_history()
    if posted and os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"folder={' '.join(posted)}\n")
    if errors:
        sys.exit("\n".join(errors))


if __name__ == "__main__":
    check() if sys.argv[1:] == ["--check"] else main()
