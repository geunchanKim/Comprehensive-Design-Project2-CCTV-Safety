"""Independent, memory-only JPEG relay. Run exactly one uvicorn worker."""
import asyncio
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from io import BytesIO
import os
import secrets
import time
import warnings

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from PIL import Image, UnidentifiedImageError

MAX_BYTES = 500_000  # 500 KB, decimal
TTL_SECONDS = 3.0
MAX_VIEWERS = 4
SEND_TIMEOUT_SECONDS = 5.0
CAMERAS = ("cam1", "cam2")


@dataclass(repr=False)
class Tokens:
    upload: str
    view: str

    @classmethod
    def from_env(cls):
        upload = os.environ.get("VIDEO_UPLOAD_TOKEN", "")
        view = os.environ.get("VIDEO_VIEW_TOKEN", "")
        if (not upload.strip() or not view.strip() or upload == view
                or any(c.isspace() for c in upload + view)
                or not (upload + view).isascii()):
            raise RuntimeError("Configure two distinct nonempty ASCII tokens without whitespace")
        return cls(upload, view)


@dataclass
class Channel:
    jpeg: bytes | None = None
    received: float | None = None
    seq: int = 0
    viewers: int = 0
    changed: asyncio.Condition = field(default_factory=asyncio.Condition)
    expired: asyncio.Event = field(default_factory=asyncio.Event)

    def expire(self, now):
        if self.received is not None and now - self.received >= TTL_SECONDS:
            self.jpeg = None
            self.received = None
            self.expired.set()

    async def publish(self, jpeg):
        async with self.changed:
            self.expire(time.monotonic())
            if self.expired.is_set():
                self.expired = asyncio.Event()
            self.jpeg = jpeg
            self.received = time.monotonic()
            self.seq += 1
            self.changed.notify_all()


class ExpiringStream(StreamingResponse):
    """Release stalled viewers on send timeout, independently of camera expiry."""
    def __init__(self, channel):
        self.channel = channel
        self.expired = channel.expired
        channel.viewers += 1
        super().__init__(self.frames(), media_type="multipart/x-mixed-replace; boundary=frame",
                         headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no",
                                  "Connection": "close"})

    async def frames(self):
        seq = -1
        yield b"--frame\r\n"
        while not self.expired.is_set():
            async with self.channel.changed:
                await self.channel.changed.wait_for(
                    lambda: self.channel.seq != seq or self.expired.is_set())
                if self.expired.is_set():
                    return
                seq = self.channel.seq
                jpeg = self.channel.jpeg
            if jpeg is not None:
                # Boundary immediately after the JPEG avoids one-frame browser lag.
                yield (f"Content-Type: image/jpeg\r\nContent-Length: {len(jpeg)}\r\n\r\n".encode()
                       + jpeg + b"\r\n--frame\r\n")
                del jpeg

    async def __call__(self, scope, receive, send):
        completed = False
        started = False

        async def tracked_send(message):
            nonlocal completed, started
            async with asyncio.timeout(SEND_TIMEOUT_SECONDS):
                await send(message)
            if message["type"] == "http.response.start":
                started = True
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                completed = True

        stream = asyncio.create_task(super().__call__(scope, receive, tracked_send))
        expiry = asyncio.create_task(self.expired.wait())
        try:
            await asyncio.wait((stream, expiry), return_when=asyncio.FIRST_COMPLETED)
            if stream.done():
                try:
                    await stream
                except* TimeoutError:
                    # Python 3.11/AnyIO may wrap send failures in ExceptionGroup.
                    pass
            else:
                stream.cancel()
                with suppress(asyncio.CancelledError):
                    await stream
                if started and not completed:
                    with suppress(TimeoutError, OSError):
                        await asyncio.wait_for(tracked_send({"type": "http.response.body", "body": b"",
                                                             "more_body": False}), timeout=0.1)
        finally:
            for task in (stream, expiry):
                task.cancel()
            try:
                await asyncio.gather(stream, expiry, return_exceptions=True)
                await self.body_iterator.aclose()
            finally:
                self.channel.viewers -= 1


def validate_jpeg(data):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as image:
                if image.format != "JPEG":
                    raise ValueError
                # Keep decode memory bounded; source cameras are 1920x1080.
                if image.width * image.height > 8_294_400:
                    raise ValueError
                image.verify()
            with Image.open(BytesIO(data)) as image:
                image.load()  # verify alone does not reject truncated JPEGs
        if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
            raise ValueError
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError,
            Image.DecompressionBombWarning):
        raise HTTPException(422, "invalid_jpeg") from None


def create_app():
    @asynccontextmanager
    async def lifespan(app):
        app.state.tokens = Tokens.from_env()
        app.state.channels = {camera: Channel() for camera in CAMERAS}

        async def reap():
            while True:
                for channel in app.state.channels.values():
                    async with channel.changed:
                        channel.expire(time.monotonic())
                        if channel.expired.is_set():
                            channel.changed.notify_all()
                await asyncio.sleep(0.025)

        task = asyncio.create_task(reap())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            for channel in app.state.channels.values():
                channel.jpeg = None
                channel.received = None
                channel.expired.set()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    def auth(request, kind):
        # Never accept query tokens; URLs can leak through proxies and history.
        expected = getattr(request.app.state.tokens, kind)
        provided = request.headers.get("authorization", "")
        scheme, _, token = provided.partition(" ")
        if scheme.lower() != "bearer" or not secrets.compare_digest(token.encode(), expected.encode()):
            raise HTTPException(401, "unauthorized", headers={"WWW-Authenticate": "Bearer"})

    def channel_for(request, camera):
        if camera not in CAMERAS:
            raise HTTPException(404, "camera_not_found")
        return request.app.state.channels[camera]

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/video/status")
    async def status(request: Request):
        auth(request, "view")
        now = time.monotonic()
        result = {}
        for camera, channel in request.app.state.channels.items():
            channel.expire(now)
            result[camera] = {"live": channel.jpeg is not None,
                              "age_ms": round((now - channel.received) * 1000)
                              if channel.received is not None else None}
        return JSONResponse(result, headers={"Cache-Control": "no-store"})

    @app.put("/video/{camera_id}", status_code=204, response_class=Response)
    async def upload(camera_id: str, request: Request):
        auth(request, "upload")
        channel = channel_for(request, camera_id)
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "image/jpeg":
            raise HTTPException(415, "jpeg_required")
        length = request.headers.get("content-length")
        if length is not None:
            try:
                size = int(length)
            except ValueError:
                raise HTTPException(400, "invalid_content_length") from None
            if size < 0:
                raise HTTPException(400, "invalid_content_length")
            if size > MAX_BYTES:
                raise HTTPException(413, "image_too_large")
        data = bytearray()
        try:
            async with asyncio.timeout(3):
                async for chunk in request.stream():
                    if len(data) + len(chunk) > MAX_BYTES:
                        raise HTTPException(413, "image_too_large")
                    data.extend(chunk)
        except TimeoutError:
            raise HTTPException(408, "upload_timeout") from None
        # Decoding must not block the expiry task or MJPEG consumers.
        async with app.state.decode_lock:
            await asyncio.to_thread(validate_jpeg, data)
        await channel.publish(bytes(data))
        return Response(status_code=204)

    @app.get("/video/{camera_id}.mjpg")
    async def video(camera_id: str, request: Request):
        auth(request, "view")
        channel = channel_for(request, camera_id)
        channel.expire(time.monotonic())
        if channel.jpeg is None:
            raise HTTPException(503, "frame_unavailable", headers={"Retry-After": "1"})
        # No await between checking and reserving: one event loop / worker.
        if channel.viewers >= MAX_VIEWERS:
            raise HTTPException(503, "viewer_limit_reached", headers={"Retry-After": "1"})
        return ExpiringStream(channel)

    app.state.decode_lock = asyncio.Lock()
    return app


app = create_app()
