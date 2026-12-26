"""오늘(한국시간) 아침 편을 세로 영상으로 만들어 릴스와 쇼츠에 올린다.

python3 scripts/publish_video.py          발행. 결과를 posts/<날짜>/video.json에 적고, 이미 올린 곳은 건너뛴다
python3 scripts/publish_video.py --check  가장 최근 편으로 영상을 만들어 인스타그램이 받아들이는지만 본다. 발행하지 않는다
"""
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import youtube
from ig import TOKEN, ApiError, call, find_account
from publish import wait
from reel import render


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


def to_instagram(video, caption, save):
    base, uid = find_account()
    container = reel_container(base, uid, video, caption)
    save({"unknown": "발행 요청을 보냈으나 결과를 확인하지 못했습니다. 인스타그램을 확인하고, 올라가지 않았으면 이 항목을 지우세요."})
    posted = {"id": call(base, f"{uid}/media_publish", creation_id=container)["id"]}
    save(posted)
    try:
        save({**posted, "url": call(base, f"{posted['id']}?fields=permalink")["permalink"]})
    except (ApiError, KeyError) as e:
        print("릴스 주소 확인 실패:", e)


def to_youtube(video, caption, spec, save):
    tags = re.findall(r"#(\S+)", caption)
    title = spec["cards"][0]["title"].replace("\n", " ")
    save(youtube.upload(video, f"{title} #Shorts", caption, tags, bool(spec.get("drive"))))


def check():
    folder = max(p.parent for p in Path("posts").glob("????-??-??/posted.json"))
    with tempfile.TemporaryDirectory() as t:
        video = Path(t, "video.mp4")
        if not render(folder, video):
            sys.exit(f"{folder}: 영상으로 만들지 않는 편입니다.")
        base, uid = find_account()
        reel_container(base, uid, video, "연결 시험")
    print("인스타그램이 영상을 받아들였습니다. 발행은 하지 않았습니다.")
    if youtube.ready():
        youtube.connect()
        print(f"유튜브: {youtube.HANDLE} 채널 연결 정상")
    else:
        print("유튜브: 아직 연결 전입니다.")


def main():
    if not youtube.ready():  # 릴스와 쇼츠는 함께 올린다
        print("유튜브가 아직 연결되지 않아 영상을 올리지 않습니다.")
        return
    folder = Path("posts") / datetime.now(timezone(timedelta(hours=9))).date().isoformat()
    if not (folder / "posted.json").exists():
        sys.exit(f"{folder}: 아침 편이 발행되지 않아 영상을 만들지 않습니다.")
    record = folder / "video.json"
    done = json.loads(record.read_text()) if record.exists() else {}
    todo = [name for name in ("instagram", "youtube") if name not in done]
    if not todo:
        print("이미 발행했습니다.")
        return
    spec = json.loads((folder / "content.json").read_text(encoding="utf-8"))
    caption = (folder / "caption.txt").read_text(encoding="utf-8").strip()
    errors = []
    with tempfile.TemporaryDirectory() as t:
        video = Path(t, "video.mp4")
        if not render(folder, video):
            print("이 편은 영상으로 만들지 않습니다.")
            return
        for name in todo:  # 한 곳이 실패해도 다른 곳에는 올린다
            def save(result, name=name):
                done[name] = result
                record.write_text(json.dumps(done, ensure_ascii=False))
            try:
                if name == "instagram":
                    to_instagram(video, caption, save)
                else:
                    to_youtube(video, caption, spec, save)
            except (ApiError, youtube.YouTubeError, OSError, KeyError, SystemExit) as e:
                errors.append(f"{name}: {e}")
    if any("id" in done.get(name, {}) for name in todo) and os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"folder={folder.as_posix()}\n")
    print("영상 발행 결과:", done)
    if errors:
        sys.exit("\n".join(errors))


if __name__ == "__main__":
    check() if sys.argv[1:] == ["--check"] else main()
