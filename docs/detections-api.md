# Detection and triangulation API

FastAPI의 `/docs`에서 동일한 명세를 대화형으로 확인할 수 있다. 서버 시작 전 `alembic upgrade head`로 테이블을 생성한다.

구역 설정 사진의 바닥 변환은 [`GET /dashboard/floor-mapping`](specs/floor-mapping.md)으로
세션·프로필별 DB 보정값을 조회한다. 기존 바닥 좌표 구역 저장 형식은 유지한다.

## 세션 규칙

### 실측 이후 합의한 서버 기본값

2026-12-01 시연 예외: 격리 서버 `32132`의 `infra/docker-compose.demo.yaml`만 `ANKLE_FOOT_Z_MAX=0.22m`로 시험 적용했다. Python·운영 서버 `32130`의 기본값 `0.15m`와 `FLOOR_TRACK_GATE_M=0.8m`는 유지한다. 시연 영상은 모두 같은 설정에서 새 세션으로 촬영하며, 기존 `0.15m` 결과와 혼합하거나 이 조정 결과를 발표 성능으로 사용하지 않는다.

2026-10-31 공유 실측 기준이다. 서버 환경변수 override가 우선하며 Python·Compose·`infra/.env.example`을 함께 확인한다. 기존 서버 `.env`의 명시값은 이 표 수정만으로 바뀌지 않는다.

| 환경변수 | 기본값 |
| --- | --- |
| `ANKLE_FOOT_Z_MIN` / `ANKLE_FOOT_Z_MAX` | `-0.1` / `0.15` m |
| `BOX_FOOT_Z_MIN` / `BOX_FOOT_Z_MAX` | `-0.35` / `0.2` m |
| `MAX_GROUND_DISTANCE_M` | `1.5` m |
| `GROUND_ANKLE_Z_M` / `SINGLE_CAMERA_ANKLE_Z_M` | `0.08` / `0.08` m |
| `FLOOR_TRACK_GATE_M` | `0.8` m |
| `MAX_SYNC_DELTA_MS` | `50` ms |
| `MAX_EPIPOLAR_ERROR_PX` | `50` px |
| `IMPROVED_FEATURES` | `cdfg` |
| `WARNING_DISTANCE_M` / `DANGER_DISTANCE_M` | `1.0` / `0.5` m |
| `ENABLE_RISK_ANALYSIS` | `false` (활성화는 별도 결정) |

상자 하단 투영 평면은 `Z=0m`이며 `/health` 설정에는 `ground_ankle_z_m`을 노출한다. 발목·상자 범위를 `-0.1~0.18m`로 통일하는 안은 미정이다. API 테스트의 가상 발목 높이 `0.3m`는 해당 fixture에서만 상한 `0.4m`를 사용한다.

실측 참조: `calib-classroom-1014-2x2b.json`, 107명 대상 기준/렌즈 보정/매칭 개선/결합의 성공은 91/100/107/107명, 평균 오차는 7.26/6.89/8.39/7.05cm, 15cm 이내는 84.1/90.7/91.6/96.3%다. 이는 공유 실측 결과이며 현재 브랜치의 재검증 결과가 아니다.

`session_id`는 한 번의 실험 실행을 식별한다. 같은 Unity 데이터를 다시 실행해 결과를 비교할 때는 `unity-classroom-01-run2`처럼 새로운 `session_id`를 사용한다. 카메라 캘리브레이션, 전역 객체 ID, detection bundle, ground truth가 모두 세션 단위로 저장되므로 새 세션에서는 캘리브레이션도 다시 등록해야 한다.

한 세션에서 `pair_id`는 실험 조건(`calibration_profile`, `algorithm`)마다 고유하다. 엣지의 최초 전송은 항상 `basic + baseline`으로 저장된다.

## 1. 카메라 캘리브레이션 등록

`PUT /cameras/{camera_id}/calibration`에 카메라별 내부 행렬 `K`, 왜곡 계수 `dist`, 회전 벡터 `rvec`, 이동 벡터 `tvec`를 등록한다. `rvec`와 `tvec`는 월드 좌표를 카메라 좌표로 변환하는 OpenCV 외부 파라미터이며, `image_size`는 `[width, height]`다.

```json
{
  "session_id": "unity-classroom-01-run1",
  "calibration_profile": "basic",
  "method": "unity-gt",
  "image_size": [1920, 1080],
  "K": [[1000, 0, 960], [0, 1000, 540], [0, 0, 1]],
  "dist": [0, 0, 0, 0, 0],
  "rvec": [0, 0, 0],
  "tvec": [0, 0, 0],
  "reproj_error_px": 0
}
```

`calibration_profile`은 `basic` 또는 `precise`이며 생략하면 `basic`이다. `basic`은 저장된 왜곡 계수와 관계없이 왜곡 보정을 적용하지 않고, `precise`는 ChArUco 내부 보정값을 적용한다. 동일한 `(session_id, camera_id, calibration_profile)`로 다시 요청하면 해당 캘리브레이션을 갱신한다.

`POST /cameras/{camera_id}/calibration/solve-pnp`는 화면 전체에 분산된 `grid_points` 6개 이상과 계산에 쓰지 않은 `validation_points`를 받는다. 격자점이 한 직선이면 HTTP 422를 반환하며, 계산 후 재투영 RMSE(px), 검증 위치 RMSE·최대 오차(cm), 검증점 수를 `precise` 프로필에 저장한다. 각 검증점은 자신의 `world.z` 높이 평면에서 오차를 계산하므로 원거리·다른 높이 점도 넣을 수 있다.

## 2. 프레임 묶음 전송

`POST /detections`는 최상위에 `session_id`, `pair_id`, 선택적인 `max_sync_delta_ms`와 서로 다른 카메라의 프레임을 정확히 2개 받는다. 각 프레임은 카메라 지연을 보정한 `ts`와 선택적인 카메라 PTS `pts_ms`, 엣지 수신 원본 epoch 시각 `recv_ms`를 받는다. 동기화 검사와 칼만 필터 시각에는 `ts`를 사용하고, `pts_ms`와 `recv_ms`는 기록·진단용으로만 사용한다. `max_sync_delta_ms`는 처음 요청할 때 세션의 실험 설정으로 고정되며 생략 시 서버 `MAX_SYNC_DELTA_MS`(기본 50ms)를 사용한다. 응답은 `pts_delta_ms`, `recv_delta_ms`, `sync_time_basis`, `max_sync_delta_ms`를 함께 제공한다.

```json
{
  "session_id": "unity-classroom-01-run1",
  "calibration_profile": "basic",
  "pair_id": 42,
  "frames": [
    {
      "camera_id": "cam1",
      "frame_id": 42,
      "ts": 1790866800000,
      "image_size": [1920, 1080],
      "detections": [
        {"track_id": 7, "cls": "person", "conf": 0.988, "bbox": [950, 400, 970, 540],
         "foot": [960, 532], "foot_src": "ankle"}
      ]
    },
    {
      "camera_id": "cam2",
      "frame_id": 42,
      "ts": 1790866800020,
      "image_size": [1920, 1080],
      "detections": [
        {"track_id": 9, "cls": "person", "conf": 0.941, "bbox": [850, 400, 870, 540],
         "foot": [860, 531], "foot_src": "ankle"}
      ]
    }
  ]
}
```

지원 클래스는 `person`, `chair`, `cart`, `desk`, `suitcase`, `backpack`이다. `bbox`는 좌상단 원점의 비정규화 픽셀 `[x1, y1, x2, y2]`다. `track_id`는 카메라 로컬 ID다.

`foot`과 `foot_src`는 선택 필드다. `foot`은 이미지 범위 안의 `[x, y]` 픽셀 좌표이며, `foot_src`는 `ankle` 또는 `box`다. `foot`이 없으면 기존 방식대로 bbox 하단 중앙을 사용하고 `foot_src`는 `box`로 저장한다.

사람 탐지는 선택적으로 `"ankles": {"left": [x, y, confidence], "right": [x, y, confidence]}`를 보낼 수 있다. 한쪽은 `null`일 수 있다. `ENABLE_ANKLE_PAIRING=true`(기본값)이면 서버가 왼발목끼리와 오른발목끼리를 각각 삼각측량한다. 두 쪽 모두 유효하면 두 3D 좌표의 평균(`mid`), 한쪽만 유효하면 해당 `left` 또는 `right`를 사용한다. 양 카메라 confidence가 `MIN_ANKLE_CONFIDENCE`(기본 0.6) 미만이거나 같은 쪽 대응이 없으면 기존 `foot`으로 fallback한다. 실제 선택은 각 `observations[].position_method`에서 확인할 수 있다.

엣지 추론 자체가 실패한 프레임은 전송하지 않는다. 정상적으로 추론했으나 탐지가 없을 때만 `detections: []`를 전송한다. 따라서 별도의 `analysis_status` 필드는 사용하지 않는다.

서버는 사람을 두 단계로 연결한다. 먼저 양쪽 카메라에서 모두 발목 좌표가 있는 사람끼리 연결하고, 남은 사람은 양쪽 모두 bbox 하단 중앙으로 다시 계산해 연결한다. `chair`와 `suitcase`는 화면 좌우 끝에서 bbox가 잘리면 반대 카메라의 bbox 폭과 깊이 비율로 원래 바닥 중심을 복원한다. `person`, `cart`, `desk`, `backpack`에는 이 복원을 적용하지 않는다.

각 단계는 에피폴라 오차, 삼각측량 높이, 두 카메라 앞쪽 여부를 헝가리안 알고리즘 실행 전에 검사한다. 기본 에피폴라 허용 오차는 50px이며 `MAX_EPIPOLAR_ERROR_PX`로 바꿀 수 있다. 연결된 로컬 track 쌍에는 세션 범위의 전역 `object_id`가 부여된다.

같은 번호 짝의 클래스가 바뀌면 기존 `track_links` 행을 새 클래스의 별도 객체로 전환하며, 과거 탐지와 객체 정보는 보존한다. DB 스키마 변경은 필요하지 않다. 이전 클래스로 돌아와도 번호 짝의 연결은 새 객체로 분리하지만, 바닥 추적이 켜진 사람의 최종 ID는 기존대로 위치 기반 추적에서 결정한다. 저장 중 무결성 오류가 발생하면 `detection_integrity_error` 로그에 세션·묶음·실험 조건과 DB 제약 이름(PostgreSQL) 또는 테이블·열 오류(SQLite)를 기록한다.

`algorithm=improved`는 각 카메라 광선과 기준 평면의 교점을 구하고 두 교점의 XY 거리로 헝가리안 매칭한다. `baseline`은 에피폴라 매칭을 사용한다. 발목은 `Z=0.08m`(`GROUND_ANKLE_Z_M`), bbox는 `Z=0m` 평면을 사용하며 기본 거리 기준은 `MAX_GROUND_DISTANCE_M=1.5`이다. 0.08m는 실측 2x2 데이터(107명)에서 같은 사람의 두 교점이 가장 가까워지는 높이로, 삼각측량한 발목 높이 중앙값(0.073m)과도 일치한다. 1.5m는 정답 쌍의 최대 교점 거리(1.40m)를 포함하는 최소값(0.5m 단위)이다. 이전 기본값 2.0m는 S4 자동 실험에서 1.0m보다 놓침이 적어 정했던 값이다(정상 추적 95.4%, 놓침 4.6%, ID 변경 1회). 응답의 `matching_method`와 `ground_distance_m`으로 실제 적용 방식을 확인할 수 있다.

`improved`에 켤 기능은 `IMPROVED_FEATURES`(기능 글자, 배포 기본값 `cdfg` = 바닥추적 + 한 카메라 보완 + 경고 유지 + 바닥 짝짓기)로 정한다. Unity 기능별 실험(2026-10-13)에서 효과가 확인된 것만 넣었고, `e`(시간차 보정)는 교차 구간 ID 바뀜이 늘어 빠졌다. `IMPROVED_FEATURES`를 비우면 아래 예전 방식(`ENABLE_*`)을 쓴다.

예전 방식의 `algorithm=improved`에서는 기본적으로 칼만 필터와 트랙 쌍 유지가 함께 적용된다. `ENABLE_KALMAN_FILTER=false`로 칼만 필터만 끌 수 있다. 활성화되면 객체별 `[x, y, z, vx, vy, vz]` 상태를 DB에 저장하고 다음 프레임에서 이어서 보정한다. 이때 `world`는 보정 위치, `raw_world`는 보정 전 위치, `velocity`는 초당 월드 좌표 속도다. `baseline`에서는 환경변수와 관계없이 적용하지 않는다.

트랙 쌍 유지는 `improved`에서 기본 활성화되며 `ENABLE_TRACK_PAIR_HOLD=false`로 이것만 끌 수 있다. 기존 카메라 간 트랙 쌍을 우선 유지하고, 새 상대의 비용이 기존 상대의 `TRACK_PAIR_IMPROVEMENT_RATIO` 배 이하인 상태가 `TRACK_PAIR_CONFIRM_FRAMES`번 연속되어야 교체를 허용한다. 기본값은 각각 `0.9`, `3`이다. 현재 상대와 도전자 연속 횟수는 `track_pair_states`에 저장된다.

세션이 처음 처리될 때 모든 실험 설정을 조건별 `session_settings`에 저장한다. `algorithm=baseline`은 epipolar, `algorithm=improved`는 ground-plane 매칭이다. `POST /sessions/{session_id}/recompute?profile=precise&algorithm=improved`는 최초 `basic + baseline` 요청의 원본 frame·bbox·foot을 대상 조건으로 다시 계산한다. 대상 조건의 기존 결과와 추적 상태는 교체된다.

재계산은 대상 결과 삭제, 전체 원본 재처리, 추적·PPE 상태 및 대시보드·경고 갱신을 하나의 트랜잭션으로 처리한다. 모든 묶음이 성공해야 한 번 커밋하며, 중간 처리나 최종 커밋이 실패하면 기존 결과를 복원한다. 일반 `/detections`의 묶음별 커밋은 유지한다. 재현 결과와 트랜잭션의 한계는 [재계산 개선 보고서](recompute-atomicity-improvement.md)를 참고한다.

`GET /health`의 `algorithms.baseline`과 `algorithms.improved`에서 각 알고리즘에 실제 적용되는 매칭, 칼만 필터, 트랙 쌍 유지, 발목 페어링 설정을 확인할 수 있다.

탐지 한 번으로 2×2 결과를 만들려면 다음 세 요청을 실행한다. 최초 결과까지 합쳐 `basic/ baseline`, `basic/improved`, `precise/baseline`, `precise/improved`가 된다.

```text
POST /sessions/{session_id}/recompute?profile=precise&algorithm=baseline
POST /sessions/{session_id}/recompute?profile=basic&algorithm=improved
POST /sessions/{session_id}/recompute?profile=precise&algorithm=improved
```

`GET /sessions/{session_id}/results.csv?profile=precise&algorithm=improved`로 조건별 결과를 받는다.

캘리브레이션 직접 등록과 solve-pnp 입력의 K는 양수 fx/fy와 마지막 행 `[0, 0, 1]`을 갖는 상삼각 pinhole 행렬이어야 한다. K·왜곡 계수·외부 파라미터는 유한값이어야 하며, 잘못된 요청은 기존 카메라 설정을 변경하기 전에 422로 거절한다. 비유한 입력이 포함된 검증 오류도 JSON-safe 422로 반환한다.

CSV 내보내기는 DB에서 `(bundle_id, object_id)`별 첫 관측을 선택하고 500행씩 읽는다. 위치 행의 대표 관측·정렬과 위험 행·설정 열을 유지한다. CSV 버퍼가 1MiB를 넘으면 서버 임시 파일로 전환하고, DB 조회가 끝난 뒤 청크로 전송한다. 다운로드 중 DB 커서를 유지하지 않으며 임시 파일은 전송 종료 시 닫는다. 큰 내보내기는 OS 임시 디스크 공간이 필요하다. 측정 조건과 재현 명령은 [개선 보고서](results-export-improvement.md)를 참고한다.

기능별 효과를 따로 재려면 `algorithm`에 기능 조합을 넣는다. `f-` 뒤에 기능 글자를 알파벳 순서로, 중복 없이 붙인다.

| 글자 | 기능 |
|---|---|
| `a` | 같은 쪽 발목끼리 삼각측량 |
| `c` | 바닥 좌표 추적: 사람 번호를 바닥 위 움직임으로 이어 붙임 (칼만 포함) |
| `d` | 한 카메라 보완: 짝이 안 된 사람을 한 카메라 바닥 투영으로 이어 붙임 (`c` 필요, 응답 `matching_method: single-camera`) |
| `e` | 시간차 보정: 두 카메라 사진 시각 차이만큼 속도로 위치 보정 (`c` 필요) |
| `f` | 경고 유지: 1.0m 안에서 켜진 경고는 1.1m를 넘어야 꺼짐 (사람-사람 경고를 결과 csv `risk` 줄로 남김) |
| `g` | 바닥 위치로 짝짓기 (없으면 에피폴라) |
| `h` | 카메라 짝 유지 |
| `k` | 칼만 필터 |

예: `recompute?profile=basic&algorithm=f-g`(기존 + 바닥 짝짓기), `algorithm=f-gk`(기존 + 바닥 짝짓기 + 칼만). `baseline`은 기능 없음, `improved`는 서버 환경 변수로 켠 기능 전부다. 잘못된 이름(`f-gg`, `f-ga`, 모르는 글자, `c` 없이 `d`·`e`)은 422로 거절한다. 결과 csv의 `settings.features`에 실제로 켠 기능이 남고, `/health`의 `feature_codes`에서 글자 목록을 확인할 수 있다. 두 query parameter의 기본값은 각각 `basic`, `baseline`이다.
위치 행에는 원본 묶음과 카메라 프레임을 추적할 수 있도록 `pair_id`, `frame_id`가 포함된다. 한 묶음의 위치 행은 대표 카메라의 `(camera_id, track_id)`를 기준으로 구분하므로, 잘못된 전역 `object_id` 충돌이 있더라도 서로 다른 사람의 행이 합쳐지지 않는다.

높이 범위는 환경변수로 바꿀 수 있다. 기본값은 `box`가 `BOX_FOOT_Z_MIN=-0.35`, `BOX_FOOT_Z_MAX=0.2`, `ankle`이 `ANKLE_FOOT_Z_MIN=-0.1`, `ANKLE_FOOT_Z_MAX=0.15`다. 발목 범위는 실측 발목 높이(-0.10~0.12m)를 포함하는 최소 범위(0.05m 단위)이다.

응답의 `matches[].world`는 기본적으로 두 관측점의 삼각측량 월드 좌표다. 발목 쌍과 사람 bbox는 항상 삼각측량을 사용한다. `chair`, `suitcase`의 bbox만 `BBOX_POSITION_METHOD=triangulate|plane|weighted-plane`으로 비교할 수 있으며 기본값은 `triangulate`다. `plane`은 두 카메라 광선과 `Z=0m` 평면의 교점을 평균하고, `weighted-plane`은 멀거나 바닥과 평행에 가까운 광선의 가중치를 낮춘다. `observations`에는 실제 계산에 사용한 `foot_pixel`, `foot_src`가 들어가며, `unmatched`에는 매칭되지 않은 카메라별 track ID가 들어간다.

```json
{
  "bundle_id": 1,
  "session_id": "unity-classroom-01-run1",
  "pair_id": 42,
  "calibration_profile": "basic",
  "sync_delta_ms": 20,
  "status": "processed",
  "matches": [],
  "unmatched": {"cam1": [7], "cam2": [9]}
}
```

## 3. 정답 좌표 전송

엣지는 Unity 데이터 폴더에서 정답 좌표를 읽어 `POST /ground-truth`로 전송한다. `world`는 `[x, y, z]`이며 카메라별 정답 bbox가 없으면 `bbox`를 생략하거나 빈 객체로 보낼 수 있다.

```json
{
  "session_id": "unity-classroom-01-run1",
  "frame": 42,
  "ts": 1790866800000,
  "objects": [
    {
      "object_id": "person_1",
      "cls": "person",
      "world": [3.12, 4.05, 0],
      "bbox": {
        "cam1": [810, 298, 907, 612],
        "cam2": [400, 279, 482, 591]
      }
    }
  ]
}
```

같은 `(session_id, frame)`의 정답을 다시 전송하면 HTTP 409를 반환한다.


## Live algorithm and alert continuity (#105)

See [configuration, alert lifecycle and position source](specs/live-alert-continuity.md).

## Chair position provenance

C/f-cd retains missing chairs for CHAIR_HOLD_MS (default 3000ms, range 0..10000; 0 disables) before risk calculation. Held positions have `position_source=held`, `position_observed_at_ms` and empty camera_tracks/observations. See [live alert continuity](specs/live-alert-continuity.md) for lifetime, CSV behavior and replay checks.

## 충돌 판정 대상 설정

`COLLISION_PERSON_PERSON`과 `COLLISION_PERSON_OBJECT`는 각각 사람–사람,
사람–물체 판정을 제어한다. 두 기본값은 `true`이며 기존 동작을 유지한다.
사람–물체만 계산하려면 `ENABLE_RISK_ANALYSIS=true`,
`COLLISION_PERSON_PERSON=false`, `COLLISION_PERSON_OBJECT=true`로 실행한다.
물체–물체 판정은 지원하지 않는다. 전체 위험 분석 기본값은 계속 `false`다.

F만 켠 경로에서는 전체 위험 분석을 끈 경우 기존처럼 사람–사람만 계산하며,
이때도 `COLLISION_PERSON_PERSON=false`가 우선한다. 두 종류를 모두 끄면
snapshot의 `collision_evaluated=false`다. 구역·보호구 판정은 독립적이다.
`/health`의 `live_settings`와 탐지 결과의 `settings`에 두 설정을 노출한다.
환경변수 변경은 재시작 후 적용하며 새 세션으로 재생한다. 기존 조건의 저장된
설정과 다르면 기존 설정 일관성 검사에서 충돌할 수 있다.

두 설정 키가 추가되기 전에 처리한 세션은 저장된 `session_settings`에
`collision_person_person`과 `collision_person_object`가 없을 수 있다.
이 경우 같은 조건으로 `/detections`를 이어 보내거나
`POST /sessions/{session_id}/recompute?profile=...&algorithm=...`로
이미 설정이 저장된 조건을 재계산하면 HTTP 409를 반환한다.
누락된 키를 자동으로 `true`로 보정하지 않는다. 대상 조건의 설정이 아직
저장되지 않았다면 이 설정 충돌은 발생하지 않으며, 다른 검증을 통과하면
재계산할 수 있다. 시연은 새 세션을 사용하고 이전 조건을 덮어쓰지 않는다.
