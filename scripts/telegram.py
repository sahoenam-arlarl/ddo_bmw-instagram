"""텔레그램 알림. 토큰, 채팅 ID, 채팅 이름은 절대 출력하지 않는다.

python3 scripts/telegram.py check   연결 확인. 1:1 채팅이면 시험 메시지를 보낸다
python3 scripts/telegram.py result  publish 워크플로의 결과를 알린다
python3 scripts/telegram.py video   video 워크플로의 결과를 알린다
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "").strip()


def call(method, **params):
    data = urllib.parse.urlencode(params).encode() if params else None
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{TOKEN}/{method}", data=data, timeout=30) as res:
            return json.load(res)["result"]
    except urllib.error.HTTPError as e:
        try:
            reason = json.load(e).get("description", "")
        except ValueError:
            reason = ""
        sys.exit(f"텔레그램 {method} 실패: {e.code} {reason}")
    except Exception as e:  # 오류 문구에 토큰이 든 주소가 섞일 수 있어 종류만 적는다
        sys.exit(f"텔레그램 {method} 실패: {type(e).__name__}")


def send(text):
    """공개 채널이나 단체방으로 잘못 나가지 않도록 1:1 채팅에만 보낸다."""
    kind = call("getChat", chat_id=CHAT)["type"]
    print("받는 곳 종류:", kind)
    if kind != "private":
        sys.exit("1:1 채팅이 아니어서 보내지 않았습니다.")
    call("sendMessage", chat_id=CHAT, text=text)
    print("텔레그램 전송 완료")


def result_text():
    """이번 실행에서 발행도 실패도 없었으면 None."""
    folders = os.environ.get("POSTED_FOLDER", "").split()
    failed = os.environ.get("JOB_STATUS") != "success"
    run = os.environ.get("RUN_URL", "")
    parts = []
    for folder in folders:
        posted = json.loads(Path(folder, "posted.json").read_text())
        topic = json.loads(Path(folder, "content.json").read_text(encoding="utf-8")).get("topic", "")
        link = posted.get("permalink", "게시물 주소는 확인하지 못했습니다. 인스타그램에서 확인해 주세요.")
        parts.append(f"[또비] ✅ 카드뉴스 발행 완료\n{Path(folder).name} · {topic}\n{link}")
    if failed and parts:
        parts.append(f"⚠️ 일부 카드의 발행이나 기록 저장에 실패했습니다.\n{run}")
    elif failed:
        parts.append(f"[또비] ❌ 카드뉴스 발행 실패\n실행 기록에서 원인을 확인해 주세요.\n{run}")
    return "\n\n".join(parts) or None


def video_text():
    parts = []
    for folder in os.environ.get("POSTED_FOLDER", "").split():
        video = json.loads(Path(folder, "video.json").read_text())
        topic = json.loads(Path(folder, "content.json").read_text(encoding="utf-8")).get("topic", "")
        links = [f"{name}: {video[key]['url']}" for key, name in (("instagram", "릴스"), ("youtube", "쇼츠")) if video.get(key, {}).get("url")]
        parts.append(f"[또비] ✅ 영상 발행 완료\n{Path(folder).name} · {topic}\n" + "\n".join(links))
    if os.environ.get("JOB_STATUS") not in ("success", "cancelled"):
        parts.append(f"[또비] ❌ 영상 발행 중 실패한 단계가 있습니다.\n실행 기록에서 원인을 확인해 주세요.\n{os.environ.get('RUN_URL', '')}")
    return "\n\n".join(parts) or None


def main():
    if not TOKEN or not CHAT:
        sys.exit("TELEGRAM_BOT_TOKEN 또는 TELEGRAM_CHAT_ID 시크릿이 비어 있습니다.")
    if sys.argv[1:] == ["check"]:
        call("getMe")
        print("봇 토큰 정상")
        send("[또비] 텔레그램 연결 시험입니다.\n앞으로 매일 발행 결과와 인스타그램 링크를 여기로 보내드려요.")
    elif sys.argv[1:] in (["result"], ["video"]):
        text = result_text() if sys.argv[1] == "result" else video_text()
        if text:
            send(text)
        else:
            print("새로 발행한 게시물이 없어 알림을 보내지 않습니다.")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
