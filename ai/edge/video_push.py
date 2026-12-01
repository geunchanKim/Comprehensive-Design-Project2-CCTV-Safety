"""
관제 화면용 카메라 영상을 중계 서버로 보낸다 (엣지 → 중계 서버 → 관제 화면)

보내는 방법
  PUT <중계 서버>/video/cam1        본문 = JPEG 한 장 (최대 500KB), 성공 204
  Authorization: Bearer <업로드용 토큰>

- 토큰은 환경변수 VIDEO_UPLOAD_TOKEN 으로만 받는다. 주소·출력·기록에 남기지 않는다
- 기본은 화면 전체를 흐리게 한 뒤 박스와 번호만 선명하게 그린다. 선명한 영상은 --relay-clear 를 줄 때만 보낸다
- https:// 만 쓰고 인증서를 확인한다. http:// 는 이 노트북(localhost)에서 테스트할 때만 쓴다. redirect 는 따라가지 않는다
- 카메라마다 전송 스레드를 따로 두고 가장 최근 프레임만 보낸다. 느리거나 실패해도 탐지 전송은 기다리지 않는다
- 실패하면 잠깐 쉬고 그때의 최신 프레임으로 다시 보낸다. 오래된 프레임은 보내지 않는다
"""

import os
import re
import threading
import time
from urllib.parse import urlsplit

import cv2
import requests

from video_stream import draw_tracks

TOKEN_ENV = "VIDEO_UPLOAD_TOKEN"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
MAX_JPEG_BYTES = 500_000
MAX_FRAME_AGE_S = 1.0                  # 이보다 오래된 프레임을 보내면 멈춘 화면이 실시간처럼 보인다
TIMEOUT_S = (3, 3)                     # 연결·보내기, 응답 기다리기
RETRY_S = (0.5, 1, 2, 5)               # 연속으로 실패할 때 쉬는 시간 (마지막 값 반복)


def check_relay_url(url: str) -> str:
    """중계 서버 주소를 확인하고 끝의 / 를 뗀다. 주소에 비밀번호가 있을 수 있어 오류에 주소를 넣지 않는다"""
    try:
        parts = urlsplit(url.strip())
        host, _ = parts.hostname, parts.port           # 포트가 숫자가 아니면 ValueError
    except ValueError:
        raise SystemExit("--relay-url 주소 형식이 잘못됐어요 (예: https://cctv.example.com)") from None
    if parts.scheme not in ("https", "http") or not host:
        raise SystemExit("--relay-url 은 https:// 로 시작해야 해요 (예: https://cctv.example.com)")
    if parts.scheme == "http" and host not in LOCAL_HOSTS:
        raise SystemExit("--relay-url 에 http:// 는 이 노트북(localhost)에서 테스트할 때만 쓸 수 있어요. https:// 를 쓰세요")
    if parts.username is not None or parts.password is not None or parts.query or parts.fragment:
        raise SystemExit(f"--relay-url 에 로그인 정보나 ?, # 값을 넣지 마세요. 토큰은 환경변수 {TOKEN_ENV} 로 받아요")
    return url.strip().rstrip("/")


def read_upload_token() -> str:
    token = os.environ.get(TOKEN_ENV, "").strip()
    if not token:
        raise SystemExit(f"환경변수 {TOKEN_ENV} 가 없어요. 넣는 방법은 ai/README.md 의 '중계 서버로 영상 보내기'를 보세요")
    if not re.fullmatch(r"[\x21-\x7e]+", token):
        raise SystemExit(f"환경변수 {TOKEN_ENV} 에 공백이나 쓸 수 없는 문자가 있어요")
    return token


def encode_jpeg(image, detections: list[dict], width: int, quality: int, clear: bool,
                max_bytes: int = MAX_JPEG_BYTES) -> bytes | None:
    """보낼 JPEG 한 장을 만든다. 크기 제한을 넘으면 화질을 낮추고, 그래도 넘으면 None"""
    out = draw_tracks(image, detections, width, blur=not clear)
    for q in (quality, 60, 40):
        ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, min(q, quality)])
        if not ok:
            raise ValueError("JPEG 압축 실패")
        if buf.size <= max_bytes:
            return buf.tobytes()
    return None


def failure_reason(status: int) -> str:
    if 300 <= status < 400:
        return f"다른 주소로 이동하라는 응답 {status} (따라가지 않음)"
    return {401: "토큰이 틀림 (401)", 404: "중계 서버에 없는 카메라나 주소 (404)", 413: "사진이 너무 큼 (413)",
            415: "JPEG 로 인식하지 못함 (415)"}.get(status, f"응답 {status}")


class _Channel:
    """카메라 한 대의 전송 스레드. 아직 보내지 못한 프레임은 새 프레임으로 바꾼다"""

    def __init__(self, camera: str, push: "VideoPush", token: str):
        self.camera = camera
        self.push = push
        self.stats = {"sent": 0, "replaced": 0, "stale": 0, "too_big": 0, "failed": 0, "bytes": 0}
        self._cond = threading.Condition()
        self._frame = None
        self._closed = False
        self._problem = ""                             # 아직 보낸 적 없음 (None = 잘 보내는 중)
        self._http = requests.Session()                # 탐지 전송과 연결을 나누고, 카메라마다 따로 쓴다
        self._http.trust_env = False                   # ~/.netrc 가 토큰 헤더를 바꾸거나 프록시를 거치지 않게
        self._http.headers.update({"Authorization": f"Bearer {token}", "Content-Type": "image/jpeg"})
        self._thread = threading.Thread(target=self._run, name=f"relay-{camera}", daemon=True)
        self._thread.start()

    def publish(self, image, detections):
        with self._cond:
            if self._frame is not None:
                self.stats["replaced"] += 1
            self._frame = (time.monotonic(), image, detections)
            self._cond.notify_all()

    def stop(self):
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    def join(self, timeout: float):
        self._thread.join(timeout=timeout)

    def _run(self):
        fails = 0
        with self._http:
            while True:
                with self._cond:
                    self._cond.wait_for(lambda: self._closed or self._frame is not None)
                    if self._closed:
                        return
                    (at, image, detections), self._frame = self._frame, None
                if time.monotonic() - at > MAX_FRAME_AGE_S:
                    self.stats["stale"] += 1
                    continue
                problem = self._send(image, detections)
                self._report(problem)
                if problem is None:
                    fails = 0
                    continue
                self.stats["failed"] += 1
                with self._cond:                       # 쉬는 중에도 종료하면 바로 끝난다
                    self._cond.wait_for(lambda: self._closed, timeout=RETRY_S[min(fails, len(RETRY_S) - 1)])
                fails += 1

    def _send(self, image, detections) -> str | None:
        """한 장을 보내고 실패 이유를 돌려준다 (성공하면 None). 예외 내용에는 헤더 값이 들어갈 수 있어 종류만 쓴다"""
        try:
            jpeg = encode_jpeg(image, detections, self.push.width, self.push.quality, self.push.clear)
            if jpeg is None:
                self.stats["too_big"] += 1
                return "사진이 500KB 를 넘음"
            # stream=True: 오류 응답의 본문은 읽지 않는다
            with self._http.put(f"{self.push.url}/video/{self.camera}", data=jpeg, timeout=TIMEOUT_S,
                                allow_redirects=False, stream=True) as r:
                if r.status_code != 204:
                    return failure_reason(r.status_code)
                r.content                              # 본문이 없는 204. 읽어야 연결을 다시 쓴다
            self.stats["sent"] += 1
            self.stats["bytes"] += len(jpeg)
            return None
        except requests.exceptions.SSLError:
            return "HTTPS 인증서나 연결 확인 실패"
        except requests.exceptions.Timeout:
            return "시간 초과"
        except requests.exceptions.ConnectionError:
            return "연결 실패"
        except Exception as e:
            return f"전송 오류 ({type(e).__name__})"

    def _report(self, problem: str | None):
        """상태가 바뀔 때만 출력한다"""
        if problem == self._problem:
            return
        self._problem = problem
        print(f"  [영상 중계] {self.camera} " + (f"{problem}. 탐지는 계속하고 영상은 다시 시도해요" if problem else "연결됨"),
              flush=True)


class VideoPush:
    """카메라별 영상을 중계 서버로 보낸다. publish() 는 프레임만 넘기고 바로 돌아온다"""

    def __init__(self, cameras, url: str, token: str, clear: bool = False, width: int = 960, quality: int = 80):
        self.url = check_relay_url(url)
        self.clear = clear
        self.width = width
        self.quality = quality
        self.channels = {cam: _Channel(cam, self, token) for cam in cameras}

    def publish(self, camera: str, image, detections: list[dict]):
        self.channels[camera].publish(image, detections)

    def close(self, wait: float = 3):
        """남은 프레임은 보내지 않고 멈춘다. 전송이 막혀 있어도 모두 합쳐 wait 초까지만 기다린다"""
        for channel in self.channels.values():
            channel.stop()
        deadline = time.monotonic() + wait
        for channel in self.channels.values():
            channel.join(max(deadline - time.monotonic(), 0))

    def stats(self) -> dict:
        return {"clear": self.clear, "cameras": {cam: dict(c.stats) for cam, c in self.channels.items()}}

    def summary(self) -> str:
        return "영상 중계: " + " | ".join(
            f"{cam} 보냄 {s['sent']}, 새 프레임으로 바뀜 {s['replaced']}, 오래돼서 버림 {s['stale']}, 실패 {s['failed']}, "
            f"평균 {s['bytes'] / max(s['sent'], 1) / 1000:.0f}KB"
            for cam, s in self.stats()["cameras"].items())


def add_relay_args(parser):
    group = parser.add_argument_group("중계 서버로 영상 보내기")
    group.add_argument("--relay-url", default=None,
                       help=f"영상 중계 서버 주소 (예: https://cctv.example.com). 토큰은 환경변수 {TOKEN_ENV}. 없으면 끄기")
    group.add_argument("--relay-clear", action="store_true",
                       help="흐리지 않은 선명한 영상을 보냄 (얼굴이 보임. HTTPS·인증 확인과 팀원 동의 후에만)")


def check_relay_args(args) -> str | None:
    """--relay-clear 를 잘못 쓰지 않았는지 보고, 확인한 중계 서버 주소를 준다 (끄면 None)"""
    if args.relay_url is None:
        if args.relay_clear:
            raise SystemExit("--relay-clear 는 --relay-url 과 함께 써야 해요")
        return None
    return check_relay_url(args.relay_url)
