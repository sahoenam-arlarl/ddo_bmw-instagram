"""유튜브 업로드. 토큰은 절대 출력하지 않는다."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

KEYS = ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")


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
    client, secret, refresh = (os.environ[k].strip() for k in KEYS)
    data = urllib.parse.urlencode({"client_id": client, "client_secret": secret, "refresh_token": refresh, "grant_type": "refresh_token"}).encode()
    with request("https://oauth2.googleapis.com/token", data) as res:
        return json.load(res)["access_token"]


def upload(path, title, description, tags, altered):
    """공개로 올리고 쇼츠 주소를 돌려준다. altered: 사진을 움직여 만든 장면이 있으면 True (유튜브의 변경된 콘텐츠 표시)"""
    auth = {"Authorization": f"Bearer {access_token()}"}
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
    return {"id": video["id"], "url": f"https://www.youtube.com/shorts/{video['id']}", "privacy": status}
