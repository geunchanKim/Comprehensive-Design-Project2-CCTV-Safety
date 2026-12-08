"""
중계 서버로 영상 보내기(video_push) 테스트. 이 컴퓨터에 작은 가짜 중계 서버를 열어 확인한다 (torch·외부 네트워크 없음)

실행 (레포 루트에서): python -m pytest ai/tests -q
"""

import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

AI_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AI_DIR / "edge"))
sys.path.insert(0, str(AI_DIR / "tools"))

import video_push  # noqa: E402
from video_push import VideoPush, check_relay_url, encode_jpeg, read_upload_token  # noqa: E402
from video_stream import BLUR_WIDTH, VideoStream, draw_tracks  # noqa: E402

TOKEN = "test-upload-token"
BOX = [{"cls": "person", "track_id": 3, "bbox": [400.0, 200.0, 800.0, 1000.0]}]


class FakeRelay:
    """받은 요청을 모아 두는 중계 서버. status 를 바꾸거나 gate 로 응답을 붙잡아 둘 수 있다"""

    def __init__(self, port=0):
        relay = self
        self.status = 204
        self.location = None
        self.gate = threading.Event()
        self.gate.set()
        self.requests = []

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_PUT(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                relay.requests.append((self.path, dict(self.headers), body, self.client_address))
                relay.gate.wait(5)
                try:
                    self.send_response(relay.status)
                    if relay.location:
                        self.send_header("Location", relay.location)
                    if relay.status != 204:
                        self.send_header("Content-Length", "0")
                    self.end_headers()
                except OSError:
                    pass

            def log_message(self, *args):
                pass

        class Server(ThreadingHTTPServer):
            daemon_threads = True
            block_on_close = False

        self.server = Server(("127.0.0.1", port), Handler)
        self.port = self.server.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.gate.set()
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def relay():
    r = FakeRelay()
    yield r
    r.close()


def wait_for(check, timeout=5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return
        time.sleep(0.01)
    pytest.fail("시간 안에 조건이 맞지 않음")


def plain(value):
    return np.full((90, 160, 3), value, np.uint8)


def shade(request):
    return int(cv2.imdecode(np.frombuffer(request[2], np.uint8), cv2.IMREAD_COLOR)[45, 80, 0])


@pytest.mark.parametrize("url, expected", [
    ("https://cctv.example.com/", "https://cctv.example.com"),
    ("https://cctv.example.com:8443", "https://cctv.example.com:8443"),
    ("http://localhost:9000", "http://localhost:9000"),
    ("http://127.0.0.1:9000/", "http://127.0.0.1:9000"),
    ("http://[::1]:9000", "http://[::1]:9000"),
])
def test_relay_url_allowed(url, expected):
    assert check_relay_url(url) == expected


@pytest.mark.parametrize("url", [
    "http://cctv.example.com", "http://192.168.0.10:9000", "http://localhost.example.com", "http://127.0.0.1@evil.example.com",
    "cctv.example.com", "ftp://cctv.example.com", "https://", "", "https://cctv.example.com:port",
    "https://user:hidden-value@cctv.example.com", "https://cctv.example.com?token=hidden-value",
    "https://cctv.example.com#hidden-value",
])
def test_relay_url_rejected_without_showing_it(url):
    with pytest.raises(SystemExit) as e:
        check_relay_url(url)
    assert "hidden-value" not in str(e.value)


def test_upload_token_comes_from_env_only(monkeypatch):
    monkeypatch.delenv("VIDEO_UPLOAD_TOKEN", raising=False)
    with pytest.raises(SystemExit):
        read_upload_token()
    monkeypatch.setenv("VIDEO_UPLOAD_TOKEN", "hidden value")
    with pytest.raises(SystemExit) as e:
        read_upload_token()
    assert "hidden" not in str(e.value)
    monkeypatch.setenv("VIDEO_UPLOAD_TOKEN", TOKEN + "\n")
    assert read_upload_token() == TOKEN


def test_blur_hides_details_but_keeps_boxes_sharp():
    rng = np.random.default_rng(0)
    image = rng.integers(0, 256, (1080, 1920, 3), np.uint8)
    original = image.copy()
    clear = draw_tracks(image, BOX, 960)
    blurred = draw_tracks(image, BOX, 960, blur=True)
    assert np.array_equal(image, original)                       # 원본에는 그리지 않음
    assert clear.shape == blurred.shape == (540, 960, 3)
    assert tuple(blurred[300, 200]) == (0, 200, 0)               # 흐리게 한 뒤에 그려서 박스 색이 그대로다
    assert np.array_equal(blurred[300, 199:202], clear[300, 199:202])
    inside, outside = (slice(120, 480), slice(220, 380)), (slice(0, 540), slice(500, 960))
    for area in (inside, outside):                               # 박스 안(사람)과 밖을 모두 흐리게 한다
        assert blurred[area].std() < clear[area].std() / 4
    assert BLUR_WIDTH <= 960 / 10


def test_encode_is_blurred_unless_clear(monkeypatch):
    used = []
    monkeypatch.setattr(video_push, "draw_tracks",
                        lambda image, detections, width, blur: used.append(blur) or image)
    encode_jpeg(plain(0), [], 960, 80, clear=False)
    encode_jpeg(plain(0), [], 960, 80, clear=True)
    assert used == [True, False]
    assert VideoPush((), "http://localhost:9", TOKEN).clear is False


def test_encode_keeps_size_limit():
    image = np.random.default_rng(0).integers(0, 256, (540, 960, 3), np.uint8)
    best = encode_jpeg(image, [], 960, 80, clear=True, max_bytes=10_000_000)
    small = encode_jpeg(image, [], 960, 80, clear=True, max_bytes=len(best) - 1)
    assert small is not None and len(small) < len(best)          # 화질을 낮춰서 맞춘다
    assert encode_jpeg(image, [], 960, 80, clear=True, max_bytes=100) is None


def test_push_follows_contract_and_reuses_connection(relay, monkeypatch, tmp_path):
    netrc = tmp_path / "netrc"                                   # netrc 가 있어도 토큰 헤더가 바뀌면 안 된다
    netrc.write_text("machine 127.0.0.1 login a password b\n")
    netrc.chmod(0o600)
    monkeypatch.setenv("NETRC", str(netrc))
    push = VideoPush(("cam1", "cam2"), relay.url + "/", TOKEN)
    try:
        for n in range(1, 4):
            push.publish("cam1", plain(50), [])
            wait_for(lambda: push.stats()["cameras"]["cam1"]["sent"] == n)
        push.publish("cam2", plain(200), [])
        wait_for(lambda: push.stats()["cameras"]["cam2"]["sent"] == 1)
    finally:
        push.close()
    assert [r[0] for r in relay.requests] == ["/video/cam1"] * 3 + ["/video/cam2"]
    for _, headers, body, _ in relay.requests:
        assert headers["Authorization"] == f"Bearer {TOKEN}"
        assert headers["Content-Type"] == "image/jpeg"
        assert body[:2] == b"\xff\xd8" and len(body) <= 500_000
    assert abs(shade(relay.requests[0]) - 50) <= 3 and abs(shade(relay.requests[3]) - 200) <= 3
    assert len({r[3] for r in relay.requests[:3]}) == 1          # 사진마다 HTTPS 연결을 새로 만들지 않는다
    assert TOKEN not in str(push.stats()) + push.summary()


def test_slow_relay_does_not_block_and_gets_latest_frame(relay):
    relay.gate.clear()
    push = VideoPush(("cam1", "cam2"), relay.url, TOKEN)
    try:
        push.publish("cam1", plain(10), [])
        wait_for(lambda: len(relay.requests) == 1)
        started = time.monotonic()
        for value in (60, 120, 240):
            push.publish("cam1", plain(value), [])
        push.publish("cam2", plain(90), [])
        assert time.monotonic() - started < 0.2                  # 탐지 스레드를 붙잡지 않는다
        wait_for(lambda: any(r[0] == "/video/cam2" for r in relay.requests))   # cam1 이 막혀도 cam2 는 보낸다
        relay.gate.set()
        wait_for(lambda: push.stats()["cameras"]["cam1"]["sent"] == 2)
    finally:
        push.close()
    cam1 = [r for r in relay.requests if r[0] == "/video/cam1"]
    assert len(cam1) == 2 and abs(shade(cam1[1]) - 240) <= 3
    assert push.stats()["cameras"]["cam1"]["replaced"] == 2


def test_push_retries_after_relay_comes_back(monkeypatch, capsys):
    monkeypatch.setattr(video_push, "RETRY_S", (0.05,))
    first = FakeRelay()
    port = first.port
    first.close()
    push = VideoPush(("cam1",), f"http://127.0.0.1:{port}", TOKEN)
    second = None
    try:
        for _ in range(3):                                       # 꺼져 있을 때 여러 번 실패해도 한 번만 알린다
            before = push.stats()["cameras"]["cam1"]["failed"]
            push.publish("cam1", plain(10), [])
            wait_for(lambda: push.stats()["cameras"]["cam1"]["failed"] > before)
        second = FakeRelay(port)
        push.publish("cam1", plain(200), [])
        wait_for(lambda: push.stats()["cameras"]["cam1"]["sent"] == 1)
    finally:
        push.close()
        if second:
            second.close()
    out = capsys.readouterr().out
    assert out.count("연결 실패") == 1 and out.count("연결됨") == 1
    assert TOKEN not in out


@pytest.mark.parametrize("status, text", [(401, "토큰이 틀림"), (404, "404"), (413, "413"), (415, "415"), (503, "503")])
def test_push_reports_rejection_without_token(relay, capsys, status, text):
    relay.status = status
    push = VideoPush(("cam1",), relay.url, TOKEN)
    push.publish("cam1", plain(10), [])
    wait_for(lambda: push.stats()["cameras"]["cam1"]["failed"] == 1)
    push.close()
    out = capsys.readouterr().out
    assert text in out and TOKEN not in out
    assert push.stats()["cameras"]["cam1"]["sent"] == 0


def test_push_does_not_follow_redirect(relay):
    other = FakeRelay()
    try:
        relay.status, relay.location = 307, f"{other.url}/video/cam1"
        push = VideoPush(("cam1",), relay.url, TOKEN)
        push.publish("cam1", plain(10), [])
        wait_for(lambda: push.stats()["cameras"]["cam1"]["failed"] == 1)
        push.close()
        assert other.requests == []
    finally:
        other.close()


def test_push_checks_certificate_and_hides_error_text(monkeypatch, capsys):
    calls = []

    def fake_send(self, request, **kwargs):
        calls.append(kwargs)
        raise video_push.requests.exceptions.SSLError(f"bad header {request.headers['Authorization']}")

    monkeypatch.setenv("REQUESTS_CA_BUNDLE", "/not-used")
    monkeypatch.setattr(video_push.requests.adapters.HTTPAdapter, "send", fake_send)
    push = VideoPush(("cam1",), "https://cctv.example.com", TOKEN)
    push.publish("cam1", plain(10), [])
    wait_for(lambda: push.stats()["cameras"]["cam1"]["failed"] == 1)
    push.close()
    assert calls[0]["verify"] is True and calls[0]["timeout"] == video_push.TIMEOUT_S
    out = capsys.readouterr().out
    assert "인증서" in out and TOKEN not in out


def test_push_skips_stale_frame(relay, monkeypatch):
    monkeypatch.setattr(video_push, "MAX_FRAME_AGE_S", -1)
    push = VideoPush(("cam1",), relay.url, TOKEN)
    push.publish("cam1", plain(10), [])
    wait_for(lambda: push.stats()["cameras"]["cam1"]["stale"] == 1)
    push.close()
    assert relay.requests == []


def test_close_does_not_wait_for_stuck_relay(relay):
    relay.gate.clear()
    push = VideoPush(("cam1", "cam2"), relay.url, TOKEN)
    for cam in ("cam1", "cam2"):
        push.publish(cam, plain(10), [])
    wait_for(lambda: len(relay.requests) == 2)
    started = time.monotonic()
    push.close(wait=0.3)
    assert time.monotonic() - started < 1                        # 카메라마다 따로가 아니라 합쳐서 0.3초


def test_local_stream_stays_clear_when_relay_is_blurred(relay):
    image = np.random.default_rng(0).integers(0, 256, (540, 960, 3), np.uint8)
    local, push = VideoStream(("cam1",), port=0), VideoPush(("cam1",), relay.url, TOKEN)
    try:
        for video in (local, push):
            video.publish("cam1", image, [])
        wait_for(lambda: push.stats()["cameras"]["cam1"]["sent"] == 1)
        _, jpeg = local.channels["cam1"].next_jpeg(0, 960, 80)
    finally:
        push.close()
        local.close()
    decode = lambda data: cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    assert decode(relay.requests[0][2]).std() < decode(jpeg).std() / 4


def test_video_error_does_not_drop_detections(tmp_path):
    from realtime import Sender

    class FakeClient:
        last_failure = None
        out_dir = tmp_path
        sent = 0

        def send(self, message, path=None, meta=None, age_ms=None):
            self.sent += 1

        def close(self, wait=0):
            pass

    class Broken:
        def publish(self, *args):
            raise RuntimeError("video")

    class Good:
        shown = []

        def publish(self, camera, image, detections):
            self.shown.append(camera)

    client, good = FakeClient(), Good()
    recorder = SimpleNamespace(corrected_ms=lambda f: f.recv_ms, tol_ms=50)
    sender = Sender("classroom-1014-s1-t1", {"cam1": lambda i: [], "cam2": lambda i: []}, client, recorder,
                    video=Broken(), relay=good)
    now = int(time.time() * 1000)
    sender.offer(1, *(SimpleNamespace(camera=c, image=plain(0), recv_ms=now, pts_ms=0.0) for c in ("cam1", "cam2")), 0)
    wait_for(lambda: client.sent == 1)
    sender.close()
    assert good.shown == ["cam1", "cam2"] and sender.stats["errors"] == 0


@pytest.mark.parametrize("args", [
    ["--relay-clear"],                                           # 보낼 곳이 없음
    ["--relay-url", "http://cctv.example.com"],
    ["--relay-url", ""],                                         # 빈 주소로 조용히 꺼지지 않게
    ["--relay-url", "https://cctv.example.com"],                 # 토큰 없음
])
def test_replay_and_realtime_check_relay_before_start(monkeypatch, tmp_path, args):
    import demo_replay
    import realtime
    monkeypatch.delenv("VIDEO_UPLOAD_TOKEN", raising=False)
    fail = lambda *a, **k: pytest.fail("확인보다 먼저 시작함")
    for name in ("get", "put"):
        monkeypatch.setattr(demo_replay.requests, name, fail)
    for name in ("VideoStream", "Recorder", "make_sender"):
        monkeypatch.setattr(realtime, name, fail)
    monkeypatch.setattr(sys, "argv", ["demo_replay.py", "s20/t2", *args])
    with pytest.raises(SystemExit):
        demo_replay.main()
    monkeypatch.setattr(sys, "argv", ["realtime.py", "--cam1", "0", "--cam2", "1", "--out", str(tmp_path), "--send",
                                      "--dry-run", "--session", "diy-1201-s1-t1", *args])
    with pytest.raises(SystemExit):
        realtime.main()


@pytest.mark.parametrize("extra", [[], ["--relay-url", "https://cctv.example.com/"],
                                   ["--relay-url", "https://cctv.example.com", "--relay-clear"]])
def test_replay_passes_relay_options_but_not_token(monkeypatch, tmp_path, capsys, extra):
    import demo_replay
    for cam in ("cam1", "cam2"):
        (tmp_path / "runs/real/classroom-1125/s20/t2" / cam).mkdir(parents=True)
    calib = tmp_path / "calib.json"
    calib.write_text("{}")
    commands = []
    monkeypatch.setenv("VIDEO_UPLOAD_TOKEN", TOKEN)
    monkeypatch.setattr(demo_replay, "AI", tmp_path)
    monkeypatch.setattr(demo_replay.requests, "get",
                        lambda *a, **k: SimpleNamespace(json=lambda: {"live_algorithm": "f-cd", "commit": "x"}))
    monkeypatch.setattr(demo_replay.subprocess, "run",
                        lambda cmd, **k: commands.append(cmd) or SimpleNamespace(returncode=0))
    monkeypatch.setattr(sys, "argv", ["demo_replay.py", "s20/t2", "--session", "classroom-1125-s20-t2-v9",
                                      "--skip-prepare", "--calib", str(calib), *extra])
    with pytest.raises(SystemExit) as e:
        demo_replay.main()
    assert e.value.code == 0
    cmd, out = commands[0], capsys.readouterr().out
    assert TOKEN not in " ".join(cmd) + out
    assert ("--relay-clear" in cmd) == ("--relay-clear" in extra)
    if extra:
        assert cmd[cmd.index("--relay-url") + 1] == "https://cctv.example.com"
        assert "VITE_CAMERA_STREAMS=cam1=/video/cam1.mjpg,cam2=/video/cam2.mjpg" in out
    else:                                                        # 켜지 않으면 예전과 같다
        assert "--relay-url" not in cmd
        assert "VITE_CAMERA_STREAMS=cam1=http://127.0.0.1:8081/cam1.mjpg" in out
