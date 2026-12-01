import asyncio
from contextlib import contextmanager, ExitStack
from io import BytesIO
import secrets
import socket
import sys
import threading
import time
from pathlib import Path

import httpx
from PIL import Image
import pytest
import uvicorn
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app as relay


def jpeg(color="gray", size=None):
    buf = BytesIO()
    Image.new("RGB", (16, 16), color).save(buf, "JPEG")
    data = buf.getvalue()
    if size is not None:
        # Valid JPEG comment segments, rather than arbitrary trailing padding.
        extra = size - len(data)
        comments = b""
        while extra:
            part = min(extra, 65537)
            if 0 < extra - part < 4:
                part -= 4
            assert part >= 4
            comments += b"\xff\xfe" + (part - 2).to_bytes(2, "big") + b"x" * (part - 4)
            extra -= part
        data = data[:2] + comments + data[2:]
    return data


@pytest.fixture
def tokens(monkeypatch):
    upload, view = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    monkeypatch.setenv("VIDEO_UPLOAD_TOKEN", upload)
    monkeypatch.setenv("VIDEO_VIEW_TOKEN", view)
    return ({"Authorization": f"Bearer {upload}", "Content-Type": "image/jpeg"},
            {"Authorization": f"Bearer {view}"})


@pytest.fixture
def client(tokens):
    with TestClient(relay.create_app()) as client:
        yield client


@pytest.mark.parametrize("mode", ["missing_upload", "missing_view", "same", "blank", "space", "unicode"])
def test_startup_rejects_invalid_tokens(tokens, monkeypatch, mode):
    if mode == "missing_upload":
        monkeypatch.delenv("VIDEO_UPLOAD_TOKEN")
    elif mode == "missing_view":
        monkeypatch.delenv("VIDEO_VIEW_TOKEN")
    elif mode == "same":
        monkeypatch.setenv("VIDEO_VIEW_TOKEN", relay.os.environ["VIDEO_UPLOAD_TOKEN"])
    else:
        monkeypatch.setenv("VIDEO_VIEW_TOKEN", {"blank": " ", "space": "a b", "unicode": "토큰"}[mode])
    with pytest.raises(RuntimeError, match="distinct nonempty"):
        with TestClient(relay.create_app()):
            pass


def test_health_and_empty_status(client, tokens):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/video/status", headers=tokens[1]).json() == {
        cam: {"live": False, "age_ms": None} for cam in relay.CAMERAS}
    assert client.get("/video/cam1.mjpg", headers=tokens[1]).status_code == 503


@pytest.mark.parametrize("camera", ["cam3", "CAM1", "cam0"])
def test_camera_allowlist(client, tokens, camera):
    assert client.put(f"/video/{camera}", headers=tokens[0], content=jpeg()).status_code == 404
    assert client.get(f"/video/{camera}.mjpg", headers=tokens[1]).status_code == 404


def test_authentication_is_separate_and_header_only(client, tokens):
    for headers in ({}, {"Authorization": "Bearer wrong"}, tokens[1]):
        assert client.put("/video/cam1", headers=headers, content=jpeg()).status_code == 401
    for path in ("/video/status", "/video/cam1.mjpg"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers=tokens[0]).status_code == 401
        assert client.get(path, params={"token": relay.os.environ["VIDEO_VIEW_TOKEN"]}).status_code == 401


@pytest.mark.parametrize("content", [b"", b"fake jpeg", b"\xff\xd8bad\xff\xd9", jpeg()[:-2]])
def test_reject_invalid_jpeg(client, tokens, content):
    assert client.put("/video/cam1", headers=tokens[0], content=content).status_code == 422


def test_reject_png_and_wrong_media_type(client, tokens):
    buf = BytesIO()
    Image.new("RGB", (4, 4)).save(buf, "PNG")
    assert client.put("/video/cam1", headers=tokens[0], content=buf.getvalue()).status_code == 422
    headers = {**tokens[0], "Content-Type": "application/octet-stream"}
    assert client.put("/video/cam1", headers=headers, content=jpeg()).status_code == 415


def test_size_boundary_and_chunked_bypass(client, tokens):
    data = jpeg(size=relay.MAX_BYTES)
    assert len(data) == 500_000
    assert client.put("/video/cam1", headers=tokens[0], content=data).status_code == 204
    assert client.put("/video/cam1", headers=tokens[0], content=data + b"x").status_code == 413
    assert client.put("/video/cam1", headers=tokens[0], content=iter([data, b"x"])).status_code == 413
    assert client.app.state.channels["cam1"].jpeg == data


def test_latest_only_and_camera_isolation(client, tokens):
    one, two = jpeg("red"), jpeg("blue")
    for data in (one, two):
        response = client.put("/video/cam1", headers=tokens[0], content=data)
        assert response.status_code == 204
        assert response.content == b""
    assert client.app.state.channels["cam1"].jpeg == two
    assert client.app.state.channels["cam2"].jpeg is None
    status = client.get("/video/status", headers=tokens[1]).json()
    assert set(status) == {"cam1", "cam2"}
    assert status["cam1"]["live"] is True
    assert isinstance(status["cam1"]["age_ms"], int)
    assert status["cam2"] == {"live": False, "age_ms": None}
    assert client.get("/video/status", headers=tokens[1]).headers["cache-control"] == "no-store"


def test_idle_image_is_deleted_without_reads(client, tokens):
    client.put("/video/cam1", headers=tokens[0], content=jpeg())
    channel = client.app.state.channels["cam1"]
    channel.received = time.monotonic() - 3.1
    deadline = time.monotonic() + 1
    while channel.jpeg is not None and time.monotonic() < deadline:
        time.sleep(0.01)
    assert channel.jpeg is None and channel.received is None and channel.expired.is_set()
    old_event = channel.expired
    assert client.put("/video/cam1", headers=tokens[0], content=jpeg()).status_code == 204
    assert old_event.is_set() and channel.expired is not old_event


def test_jpeg_decode_does_not_block_expiry(client, tokens, monkeypatch):
    client.put("/video/cam1", headers=tokens[0], content=jpeg())
    channel = client.app.state.channels["cam1"]
    channel.received = time.monotonic() - 2.9
    original = relay.validate_jpeg

    def slow(data):
        time.sleep(0.25)
        assert channel.jpeg is None
        original(data)

    monkeypatch.setattr(relay, "validate_jpeg", slow)
    assert client.put("/video/cam2", headers=tokens[0], content=jpeg()).status_code == 204


@contextmanager
def server():
    app = relay.create_app()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        config = uvicorn.Config(app, access_log=False, log_level="error")
        instance = uvicorn.Server(config)
        thread = threading.Thread(target=instance.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        deadline = time.monotonic() + 5
        while not instance.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert instance.started
        try:
            yield f"http://127.0.0.1:{sock.getsockname()[1]}", app
        finally:
            instance.should_exit = True
            thread.join(5)
            assert not thread.is_alive()


def test_real_http_stream_expires_at_three_seconds_and_recovers(tokens):
    with server() as (url, app), httpx.Client(base_url=url, timeout=6) as client:
        data = jpeg()
        assert client.put("/video/cam1", headers=tokens[0], content=data).status_code == 204
        started = time.monotonic()
        with client.stream("GET", "/video/cam1.mjpg", headers=tokens[1]) as response:
            assert response.status_code == 200
            assert response.headers["x-accel-buffering"] == "no"
            assert response.headers["connection"] == "close"
            body = b"".join(response.iter_bytes())
        elapsed = time.monotonic() - started
        assert 2.5 < elapsed < 4.5
        assert data in body and body.count(b"Content-Type: image/jpeg") == 1
        assert app.state.channels["cam1"].jpeg is None
        assert client.get("/video/cam1.mjpg", headers=tokens[1]).status_code == 503
        assert client.put("/video/cam1", headers=tokens[0], content=data).status_code == 204


def test_backpressured_stream_is_cancelled_on_expiry():
    async def run():
        channel = relay.Channel()
        await channel.publish(jpeg())
        stream = relay.ExpiringStream(channel)
        blocked = asyncio.Event()
        cancelled = asyncio.Event()

        async def send(message):
            if message["type"] == "http.response.body" and message.get("more_body"):
                blocked.set()
                try:
                    await asyncio.Future()
                except asyncio.CancelledError:
                    cancelled.set()
                    raise

        async def receive():
            await asyncio.Future()

        task = asyncio.create_task(stream({"type": "http", "asgi": {"spec_version": "2.0"}}, receive, send))
        await asyncio.wait_for(blocked.wait(), 1)
        channel.received = time.monotonic() - 3.1
        channel.expire(time.monotonic())
        await asyncio.wait_for(task, 1)
        assert cancelled.is_set()
        assert channel.viewers == 0
    asyncio.run(run())


def test_real_http_viewer_limit_is_per_camera_and_disconnect_releases_slot(tokens):
    with server() as (url, app), httpx.Client(base_url=url, timeout=2) as client, ExitStack() as streams:
        for camera in relay.CAMERAS:
            assert client.put(f"/video/{camera}", headers=tokens[0], content=jpeg()).status_code == 204
        opened = []
        for camera in relay.CAMERAS:
            for _ in range(4):
                response = streams.enter_context(client.stream("GET", f"/video/{camera}.mjpg", headers=tokens[1]))
                assert response.status_code == 200
                opened.append(response)
            response = client.get(f"/video/{camera}.mjpg", headers=tokens[1])
            assert response.status_code == 503
            assert response.json() == {"detail": "viewer_limit_reached"}
            assert response.headers["retry-after"] == "1"
        opened[0].close()
        deadline = time.monotonic() + 1
        while app.state.channels["cam1"].viewers == 4 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert app.state.channels["cam1"].viewers == 3
        assert app.state.channels["cam2"].viewers == 4
        with client.stream("GET", "/video/cam1.mjpg", headers=tokens[1]) as response:
            assert response.status_code == 200
        assert client.get("/video/cam2.mjpg", headers=tokens[1]).status_code == 503


def test_stalled_viewers_release_slots_while_uploads_and_healthy_viewer_continue(tokens):
    async def run():
        app = relay.create_app()
        tasks = []
        scope = {"type": "http", "asgi": {"spec_version": "2.0"}, "http_version": "1.1",
                 "method": "GET", "scheme": "http", "path": "/video/cam1.mjpg",
                 "raw_path": b"/video/cam1.mjpg", "query_string": b"",
                 "headers": [(b"authorization", tokens[1]["Authorization"].encode())],
                 "server": ("test", 80), "client": ("test", 1234), "root_path": ""}

        async def receive():
            await asyncio.Future()

        async with app.router.lifespan_context(app), httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            data = jpeg()

            async def upload():
                while True:
                    response = await client.put("/video/cam1", headers=tokens[0], content=data)
                    assert response.status_code == 204
                    await asyncio.sleep(0.05)

            assert (await client.put("/video/cam1", headers=tokens[0], content=data)).status_code == 204
            channel = app.state.channels["cam1"]
            healthy_frames = []

            async def healthy_send(message):
                if message["type"] == "http.response.body" and data in message.get("body", b""):
                    healthy_frames.append(time.monotonic())

            blocked = [asyncio.Event() for _ in range(3)]

            def stalled_send(event):
                async def send(message):
                    if message["type"] == "http.response.body" and message.get("more_body"):
                        event.set()
                        await asyncio.Future()
                return send

            try:
                publisher = asyncio.create_task(upload())
                tasks.append(publisher)
                stalled = [asyncio.create_task(app(scope, receive, stalled_send(event))) for event in blocked]
                tasks.extend(stalled)
                healthy = asyncio.create_task(app(scope, receive, healthy_send))
                tasks.append(healthy)
                await asyncio.wait_for(asyncio.gather(*(event.wait() for event in blocked)), 1)
                assert channel.viewers == 4
                response = await client.get("/video/cam1.mjpg", headers=tokens[1])
                assert response.status_code == 503 and response.json()["detail"] == "viewer_limit_reached"
                # Pass camera TTL while continuing valid HTTP uploads: expiry cannot free these slots.
                await asyncio.sleep(3.2)
                assert not channel.expired.is_set() and channel.viewers == 4
                frames_before_timeout = len(healthy_frames)
                await asyncio.wait_for(asyncio.gather(*stalled), 4)
                assert channel.viewers == 1 and not channel.expired.is_set()
                assert not healthy.done() and not publisher.done()
                assert len(healthy_frames) > frames_before_timeout
                # Exercise the route again: the released slot must admit a new viewer with HTTP 200.
                admitted = asyncio.Event()

                async def replacement_send(message):
                    if message["type"] == "http.response.start":
                        assert message["status"] == 200
                        admitted.set()
                    await healthy_send(message)

                tasks.append(asyncio.create_task(app(scope, receive, replacement_send)))
                await asyncio.wait_for(admitted.wait(), 1)
                assert channel.viewers == 2
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
            assert channel.viewers == 0
    asyncio.run(run())


def test_send_timeout_does_not_include_waiting_for_new_frame(monkeypatch):
    monkeypatch.setattr(relay, "SEND_TIMEOUT_SECONDS", 0.05)

    async def run():
        channel = relay.Channel()
        data = jpeg()
        await channel.publish(data)
        frames = []

        async def send(message):
            if data in message.get("body", b""):
                frames.append(message)

        async def receive():
            await asyncio.Future()

        stream = relay.ExpiringStream(channel)
        task = asyncio.create_task(stream({"type": "http", "asgi": {"spec_version": "2.0"}}, receive, send))
        try:
            await asyncio.sleep(0.15)
            assert not task.done() and channel.viewers == 1 and len(frames) == 1
            await channel.publish(data)
            await asyncio.sleep(0.15)
            assert not task.done() and len(frames) == 2
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        assert channel.viewers == 0
    asyncio.run(run())


@pytest.mark.parametrize("other_error", [False, True])
def test_grouped_send_timeout_preserves_unrelated_errors(monkeypatch, other_error):
    async def grouped_failure(self, scope, receive, send):
        errors = [TimeoutError()]
        if other_error:
            errors.append(ValueError("unexpected failure"))
        raise ExceptionGroup("send failures", errors)

    monkeypatch.setattr(relay.StreamingResponse, "__call__", grouped_failure)

    async def run():
        channel = relay.Channel()
        stream = relay.ExpiringStream(channel)
        if other_error:
            with pytest.raises(ExceptionGroup) as caught:
                await stream({}, None, None)
            assert len(caught.value.exceptions) == 1
            assert isinstance(caught.value.exceptions[0], ValueError)
        else:
            await stream({}, None, None)
        assert channel.viewers == 0
    asyncio.run(run())
