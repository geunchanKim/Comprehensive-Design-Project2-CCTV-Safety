# 독립 영상 중계 서버

기존 FastAPI 백엔드·DB와 연결하지 않는다. `cam1`, `cam2`의 최신 JPEG만 각각 메모리에 두고 MJPEG로 전달한다. 세션·탐지·위험구역·경고 저장은 기존 서버의 역할이다. 이 디렉터리는 #129 코드 없이 단독으로 실행된다. 엣지 PUT 송신기는 별도 PR에서 제공하며, JPEG를 중계로 직접 전송한다. #129의 로컬 MJPEG 출력은 읽지 않는다.

## 실행

성윤이 서로 다른 업로드·보기 토큰을 생성한다. `.env.example`을 `.env`로 복사한 뒤 안전한 편집기에서 두 값을 채운다. 빈 값, 같은 값, 공백 또는 비 ASCII 문자가 있는 값은 시작할 수 없다. `.env`를 커밋·전송하지 않는다. 실제 토큰을 CLI 인수·URL·단톡방·스크린샷에 넣지 않는다.

```sh
cd video-relay
cp .env.example .env
# 비공개로 .env 편집. Linux에서는 chmod 600 .env
docker compose up -d --build
curl --fail http://127.0.0.1:8082/health
docker compose down
```

포트는 `127.0.0.1:8082`에만 바인딩한다. Docker 내부의 `0.0.0.0:8000`과 구분한다. 컨테이너는 비특권 사용자·읽기 전용 파일시스템으로 실행하며 영상 볼륨이 없다. uvicorn worker는 **1개**로 고정한다. worker나 인스턴스를 늘리면 메모리가 분리되어 업로드와 보기가 서로 다른 상태를 볼 수 있다. 재시작하면 이미지가 사라진다.

Python 3.11 이상 로컬 실행:

```sh
python -m venv .venv
# Linux: . .venv/bin/activate / PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
# 두 토큰을 프로세스 환경변수에 안전하게 설정한 뒤 실행한다.
python -m uvicorn app:app --host 127.0.0.1 --port 8082 --workers 1 --no-access-log --no-proxy-headers
```

`.env`는 Docker Compose가 읽는다. 위 Python 명령은 `.env`를 자동으로 읽지 않는다. 앱 access log는 비활성화하며 인증 실패·시작 오류도 토큰 값을 출력하지 않는다. 운영에서 debug·요청 헤더 덤프를 켜지 않는다. `docker compose config`나 컨테이너 환경 조회 결과에는 실제 토큰이 나타날 수 있으므로 공유하지 않는다.

## API 계약

엣지 연동 계약에 맞춰 아래 API를 제공한다. 업로드 한도는 **500KB=500,000바이트**다.

| API | 인증 | 성공 응답 |
| --- | --- | --- |
| `GET /health` | 없음 | `200 {"status":"ok"}` |
| `PUT /video/{camera_id}` | 업로드 토큰 | `204` (본문 없음) |
| `GET /video/{camera_id}.mjpg` | 보기 토큰 | `200 multipart/x-mixed-replace; boundary=frame` |
| `GET /video/status` | 보기 토큰 | 아래 JSON |

```json
{"cam1":{"live":true,"age_ms":84},"cam2":{"live":false,"age_ms":null}}
```

인증은 `Authorization: Bearer <token>` 헤더만 사용한다. 업로드 토큰으로 보기·상태 조회를 할 수 없고 보기 토큰으로 업로드할 수 없다. query token, 쿠키, URL 내 비밀값 인증은 지원하지 않는다. `/health`는 영상·토큰·설정 값을 반환하지 않는다.

PUT 본문은 multipart가 아닌 JPEG 바이너리이며 `Content-Type: image/jpeg`를 사용한다. Content-Length 유무와 관계없이 읽은 바이트를 제한한다. 디코딩 가능한 JPEG인지 확인하고 8,294,400픽셀 초과 영상도 거부한다. 잘못된 업로드는 기존 유효 이미지를 교체하거나 유효기간을 늘리지 않는다. 업로드 본문 수신 제한은 3초다.

| HTTP | `detail` | 조건 |
| --- | --- | --- |
| 400 | `invalid_content_length` | 잘못되거나 음수인 Content-Length |
| 401 | `unauthorized` | 토큰 누락·오류·용도 불일치 (`WWW-Authenticate: Bearer`) |
| 404 | `camera_not_found` | cam1·cam2 이외 카메라 |
| 408 | `upload_timeout` | 본문을 3초 안에 받지 못함 |
| 413 | `image_too_large` | 500,000바이트 초과 |
| 415 | `jpeg_required` | Content-Type이 image/jpeg가 아님 |
| 422 | `invalid_jpeg` | 비 JPEG·손상·빈 이미지·픽셀 제한 초과 |
| 503 | `viewer_limit_reached` | 해당 카메라 시청 연결이 이미 4개 (`Retry-After: 1`) |
| 503 | `frame_unavailable` | 새 이미지 없음·3초 만료 (`Retry-After: 1`) |

Content-Type이 image/jpeg여도 실제 파일이 PNG 등 JPEG가 아니거나 손상되었다면 422 invalid_jpeg를 반환한다.

카메라별 시청 연결은 최대 4개다. 5번째 연결은 503으로 거절하며, 화면 닫기·연결 끊김·영상 만료 시 자리를 반환한다. cam1과 cam2의 제한은 독립적이다.

각 HTTP 전송(`send`)은 최대 5초만 기다린다. 영상 업로드가 계속되어도 수신을 멈춘
시청자의 막힌 전송은 취소하고 자리를 반환한다. 새 사진을 기다리는 시간은 이 제한에
포함하지 않으며 정상 수신 중인 다른 시청자는 유지한다.

오류 본문은 `{"detail":"..."}`이다. 스트림 시작 뒤 만료 시에는 이미 보낸 HTTP 200을 바꿀 수 없으므로 본문 전송을 끝내고 연결을 종료한다. 마지막 수신 시각은 monotonic clock으로 계산하며 25ms 간격으로 만료를 확인한다. 느린 시청자의 막힌 전송도 취소한다. 새 이미지가 들어와도 이전에 만료된 연결을 되살리지 않는다. 시청자는 503·연결 종료 후 지연을 두고 다시 연결한다.

## 엣지·프론트·홈서버 연결

흐름은 `엣지 JPEG → HTTPS PUT → 중계 메모리 → HTTPS MJPEG → 프론트`다. 엣지는 `/video/cam1`, `/video/cam2`로 직접 PUT 전송한다. 프론트는 `/video/cam1.mjpg`, `/video/cam2.mjpg`를 시청한다. 중계 프로그램은 탐지와 경고를 처리하지 않는다.

브라우저 `<img src>`는 임의 Authorization 헤더를 넣을 수 없다. **실제 보기 토큰을 VITE 환경변수나 URL에 넣으면 안 된다.** 성윤의 프론트 서버/BFF에서 사용자 접근을 확인하고 서버 환경의 보기 토큰을 헤더에 넣어 중계한다. 프론트의 same-origin 영상 주소는 그 프록시를 가리킨다. 이 프로그램에는 사용자 로그인·BFF가 포함되지 않는다. 익명 공개 프록시로 만들지 않는다.

홈서버 설치·도메인·HTTPS·프록시 인증은 성윤 담당이다. 프록시는 스트림 buffering·cache를 끄고 `Authorization`을 전달하며, 요청 헤더·query 비밀값·이미지 본문을 로그에 기록하지 않는다. 업로드 한도를 앱의 500,000바이트와 맞추고 TLS 양쪽 경로를 확인한다. 앱 자체는 CORS를 열지 않는다. loopback 포트를 인터넷에 직접 노출하지 않는다.

외부 테스트는 흐린 영상으로 먼저 한다. 얼굴이 선명한 영상은 **HTTPS·인증 확인과 세 사람 동의** 후 사용한다. 홈서버 사용 가능 여부는 성윤의 12/2 10시 확인에 따른다. 기존 시연 서버와 `ai.iweave.kr`은 변경·확인하지 않는다.

## 테스트

저장소 루트에서:

```sh
python -m pip install -r video-relay/requirements-dev.txt
python -m pytest video-relay/tests -q --confcutdir=video-relay/tests --rootdir=.
```

토큰은 테스트마다 임의 생성한 임시 값만 사용하며 JPEG는 메모리에서 생성한다. 인증 분리·시작 실패·카메라 제한·실제 JPEG 디코딩·500,000바이트 경계·chunked 초과·최신 이미지 교체·카메라 분리·유휴 자동 삭제·디코딩 중 만료·실제 HTTP 3초 종료/복구·느린 전송 취소·카메라별 4개 시청 제한·연결 종료 후 자리 반환을 검증한다.

계속된 HTTP 업로드 중 ASGI `send`를 멈춘 시청자 3명과 정상 수신자 1명을 두어,
3초 만료 전후에도 연결 제한이 유지되고 5초 전송 제한 뒤 새 시청자가 들어오는지 검증한다.
새 사진을 기다리는 시간이 전송 제한에 포함되지 않는지도 확인한다.

이 PC에서는 Windows/Python 3.12 로컬 테스트를 실행했다. Docker 이미지 빌드는 PR의 Video relay CI에서 확인한다. CI는 Python 3.11 테스트와 Docker 빌드를 실행한다. HTTPS·외부 프론트·홈서버 설치는 로컬 테스트 결과에 포함하지 않는다.
