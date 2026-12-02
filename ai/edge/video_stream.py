"""
관제 화면용 카메라 영상: 탐지한 프레임에 박스와 번호를 그려 카메라마다 MJPEG 주소 하나로 내보낸다

주소 (관제 화면은 <img> 로 바로 띄운다)
  http://<노트북>:8081/cam1.mjpg
  http://<노트북>:8081/cam2.mjpg

- 박스 번호(#3)는 서버로 보낸 track_id 와 같다 = 서버 응답 camera_tracks 의 번호 = 화면의 "영상 #3"
- 탐지를 마친 프레임만 내보낸다. 그래서 박스와 사람 위치가 어긋나지 않는다
- 그리기·JPEG 압축은 보는 사람이 있을 때 이 서버 스레드에서 한다. 탐지 스레드는 프레임만 넘긴다
- 보는 쪽이 느리면 밀린 프레임은 건너뛰고 가장 최근 것만 보낸다
- 얼굴이 나오므로 기본은 이 노트북(127.0.0.1)에서만 열린다. 이 파일은 영상을 서버로 올리거나 저장하지 않는다.
  (중계 서버로 보내는 기능은 video_push.py)
  인증이 없으니 다른 노트북에서 볼 때만 믿을 수 있는 네트워크에서 --video-host 를 준다
"""

import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2

BOUNDARY = "frame"
COLORS = {"person": (0, 200, 0), "chair": (220, 0, 220)}   # 나머지는 OTHER
OTHER = (0, 165, 255)
BLUR_WIDTH = 80                        # 흐리게 할 때 줄이는 가로 크기. 작을수록 더 흐리다


def blur_frame(image):
    """화면 전체를 아주 작게 줄였다가 다시 키운다. 세부 정보가 없어져 되돌릴 수 없다"""
    h, w = image.shape[:2]
    small_w = min(BLUR_WIDTH, w)
    small = cv2.resize(image, (small_w, max(round(h * small_w / w), 1)), interpolation=cv2.INTER_AREA)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


def draw_tracks(image, detections: list[dict], width: int, blur: bool = False):
    """가로 width 로 줄인 복사본에 박스와 '클래스 #번호'를 그린다 (원본은 그대로).
    blur 면 먼저 화면 전체를 흐리게 하고, 박스와 번호는 그 위에 선명하게 그린다"""
    h, w = image.shape[:2]
    scale = min(1.0, width / w)
    out = cv2.resize(image, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA) if scale < 1 else image.copy()
    if blur:
        out = blur_frame(out)
    for d in detections:
        x1, y1, x2, y2 = (round(v * scale) for v in d["bbox"])
        color = COLORS.get(d["cls"], OTHER)
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
        label = f"{d['cls']} #{d['track_id']}"
        (tw, th), base = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
        top = max(y1 - th - base - 4, 0)                   # 박스가 화면 맨 위면 이름표를 안쪽에 그린다
        cv2.rectangle(out, (x1, top), (x1 + tw + 6, top + th + base + 4), color, -1)
        cv2.putText(out, label, (x1 + 3, top + th + 2), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    return out


class _Channel:
    """카메라 한 대의 가장 최근 프레임. 같은 프레임은 여러 명이 봐도 한 번만 압축한다"""

    def __init__(self):
        self.cond = threading.Condition()
        self.seq = 0
        self.frame = None
        self.closed = False
        self._encode_lock = threading.Lock()
        self._jpeg = (0, b"")

    def publish(self, image, detections):
        with self.cond:
            self.seq += 1
            self.frame = (self.seq, image, detections)
            self.cond.notify_all()

    def close(self):
        with self.cond:
            self.closed = True
            self.cond.notify_all()

    def next_jpeg(self, last_seq: int, width: int, quality: int):
        """last_seq 보다 새로운 프레임을 기다려 (번호, JPEG)를 준다. 끝났으면 None"""
        with self.cond:
            self.cond.wait_for(lambda: self.closed or self.seq > last_seq)
            if self.closed:
                return None
            seq, image, detections = self.frame
        with self._encode_lock:
            if self._jpeg[0] < seq:
                ok, buf = cv2.imencode(".jpg", draw_tracks(image, detections, width), [cv2.IMWRITE_JPEG_QUALITY, quality])
                if not ok:
                    raise ValueError("JPEG 압축 실패")
                self._jpeg = (seq, buf.tobytes())
            return self._jpeg


class VideoStream:
    """카메라별 MJPEG 서버. publish() 로 프레임을 넘기면 보고 있는 화면에 보낸다"""

    def __init__(self, cameras, host: str = "127.0.0.1", port: int = 8081, width: int = 960, quality: int = 80):
        self.channels = {cam: _Channel() for cam in cameras}
        channels = self.channels

        class Handler(BaseHTTPRequestHandler):
            timeout = 5                                    # 받지 않는 화면 때문에 스레드가 계속 남지 않게

            def do_GET(self):
                name = self.path.split("?")[0].strip("/")
                channel = channels.get(name.removesuffix(".mjpg")) if name.endswith(".mjpg") else None
                if channel is None:
                    self.send_error(404)
                    return
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", f"multipart/x-mixed-replace; boundary={BOUNDARY}")
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(f"--{BOUNDARY}\r\n".encode())
                    seq = 0
                    while (item := channel.next_jpeg(seq, width, quality)) is not None:
                        seq, jpeg = item
                        # 경계를 프레임 바로 뒤에 붙인다. 다음 프레임 앞에 붙이면 브라우저가 한 장 늦게 그린다
                        self.wfile.write(f"Content-Type: image/jpeg\r\nContent-Length: {len(jpeg)}\r\n\r\n".encode()
                                         + jpeg + f"\r\n--{BOUNDARY}\r\n".encode())
                except OSError:                            # 화면을 닫거나 오래 안 받음 (연결 끊김·시간 초과)
                    pass
                finally:
                    self.close_connection = True

            def log_message(self, *args):
                pass

        class Server(ThreadingHTTPServer):
            allow_reuse_address = os.name != "nt"          # Windows 에서는 켜 두면 쓰고 있는 포트도 또 열린다
            daemon_threads = True
            block_on_close = False

        try:
            self._server = Server((host, port), Handler)
        except OSError as e:
            raise SystemExit(f"영상 주소를 열 수 없어요 ({host}:{port}): {e}\n"
                             f"  다른 재생이 켜져 있는지 확인하거나 --video-port 를 바꾸세요")
        self.host, self.port = self._server.server_address[:2]
        self._thread = threading.Thread(target=self._server.serve_forever, name="video", daemon=True)
        self._thread.start()

    def url(self, camera: str) -> str:
        return f"http://{self.host}:{self.port}/{camera}.mjpg"

    def publish(self, camera: str, image, detections: list[dict]):
        self.channels[camera].publish(image, detections)

    def close(self):
        for channel in self.channels.values():
            channel.close()
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=2)


def add_video_args(parser):
    group = parser.add_argument_group("관제 화면 영상")
    group.add_argument("--video-port", type=int, default=0,
                       help="카메라별 MJPEG 영상을 내보낼 포트 (예: 8081, 0 = 끄기)")
    group.add_argument("--video-host", default="127.0.0.1",
                       help="영상을 열 주소. 기본은 이 노트북만. 다른 노트북에서 보려면 이 노트북의 IP (인증 없음)")
