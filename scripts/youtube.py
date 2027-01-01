"""유튜브 업로드. 토큰은 절대 출력하지 않는다."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

HANDLE = "@ddobmw"  # 이 채널이 아니면 올리지 않는다
CLIENT_ID = "175368751039-plsj45pi2mpls6dap0d6ps2v8l6d398g.apps.googleusercontent.com"  # 구글 프로젝트 ddobmw. 공개되어도 되는 값
KEYS = ("YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")


class YouTubeError(Exception):
    pass


def ready():
    return all(os.environ.get(k, "").strip() for k in KEYS)


def request(url, data=None, headers=None, method="POST"):
    try:
        return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers or {}, method=method), timeout=300)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        for k in KEYS:
            body = body.replace(os.environ.get(k, "").strip() or "\0", "***")
        raise YouTubeError(f"{urllib.parse.urlsplit(url).path}: {e.code} {body[:500]}") from None


def access_token():
    secret, refresh = (os.environ[k].strip() for k in KEYS)
    data = urllib.parse.urlencode({"client_id": CLIENT_ID, "client_secret": secret, "refresh_token": refresh, "grant_type": "refresh_token"}).encode()
    with request("https://oauth2.googleapis.com/token", data) as res:
        return json.load(res)["access_token"]


def connect():
    """접근 토큰을 돌려준다. 연결된 채널이 HANDLE이 아니면 멈춘다."""
    token = access_token()
    with request("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true", headers={"Authorization": f"Bearer {token}"}, method="GET") as res:
        found = [c["snippet"].get("customUrl", "").lower() for c in json.load(res).get("items", [])]
    if HANDLE not in found:
        raise YouTubeError(f"연결된 채널이 {HANDLE}이 아닙니다. 보이는 채널: {found or '없음'}")
    return token


def upload(path, title, description, tags, altered, short=True):
    """공개로 올리고 영상 주소를 돌려준다. short: 쇼츠면 True. altered: 사진을 움직여 만든 장면이 있으면 True (유튜브의 변경된 콘텐츠 표시)"""
    auth = {"Authorization": f"Bearer {connect()}"}
    meta = {"snippet": {"title": title[:100], "description": description, "tags": tags, "categoryId": "2", "defaultLanguage": "ko"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": altered}}
    size = path.stat().st_size
    with request("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status", json.dumps(meta).encode(),
                 {**auth, "Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)}) as res:
        session = res.headers["Location"]
    with request(session, path.read_bytes(), {**auth, "Content-Type": "video/mp4"}, "PUT") as res:
        video = json.load(res)
    status = video.get("status", {}).get("privacyStatus")
    print("유튜브 채널:", video.get("snippet", {}).get("channelTitle"), "공개 상태:", status)
    return {"id": video["id"], "url": f"https://www.youtube.com/{'shorts/' if short else 'watch?v='}{video['id']}", "privacy": status}
