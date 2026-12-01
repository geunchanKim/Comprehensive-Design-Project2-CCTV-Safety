# 구역 설정용 바닥 변환 API

`GET /dashboard/floor-mapping?session_id=...&calibration_profile=basic&algorithm=baseline`

다른 dashboard API와 동일하게 세 조건을 모두 전달한다. 모두 생략하면
`DASHBOARD_SESSION_ID`, `DASHBOARD_CALIBRATION_PROFILE`, `DASHBOARD_ALGORITHM`을 사용한다.
DB의 해당 조건 DashboardState에서 좌표계·지도 범위를, 해당 세션·프로필의 Camera에서
K·R·t와 영상 크기를 읽는다. algorithm은 지도 설정 선택에만 쓰이며 보정값은 공유한다.

응답은 프론트 `public/zone-select/floor-mapping.json`의 런타임 형식을 따른다.

```json
{
  "coordinate_frame_id": "classroom-1125-xy",
  "calibration": "session-id (basic, pinhole; lens distortion not corrected)",
  "image_size": [1920, 1080],
  "map_bounds": {"x_min": -1.5, "x_max": 4.5, "y_min": -4, "y_max": 3},
  "cameras": {
    "cam1": {
      "image": "cam1.jpg",
      "image_to_floor": [[0.001, 0, -0.96], [0, 0.001, -0.54], [0, 0, 0.2]],
      "floor_to_image": [[1000, 0, 4800], [0, 1000, 2700], [0, 0, 5]]
    }
  },
  "check_points": [],
  "distortion_corrected": false
}
```

행렬 예시는 K의 fx=fy=1000, cx=960, cy=540, R=I, t=[0,0,5]인 경우다.
월드 좌표는 m 단위 XY이며 바닥은 Z=0이다.
`floor_to_image = K @ [R[:,0], R[:,1], t]`, `image_to_floor`는 그 역행렬이다.
점 `[x,y,1]` 또는 `[u,v,1]`에 행렬을 곱한 뒤 세 번째 성분으로 나눈다.
행렬의 부호·스케일을 정규화하지 않아 프론트의 `w > 0` 앞쪽 판정을 유지한다.

`image`는 기존 파일명 규칙 `{camera_id}.jpg`이며 서버가 사진을 제공하거나 최신 촬영본임을
보장하는 필드가 아니다. 프론트 사진은 선택한 세션·프로필의 보정에 대응하는 해상도·크롭을
사용해야 한다. `check_points`는 고정 JSON의 수작업 검증 자료이므로 빈 배열을 반환하고,
선택 필드인 `example_zones_px`는 반환하지 않는다.

basic·precise 모두 렌즈 왜곡을 적용하지 않는 pinhole 근사다. precise의 K·R·t도 선택할 수
있지만 raw 사진의 왜곡까지 3×3 행렬로 표현할 수는 없다. `distortion_corrected=false`로
이를 명시한다. 왜곡을 반영한 꼭짓점 재계산은 이번 API 범위에 포함하지 않는다.

응답은 `Cache-Control: no-store`이며 보정을 갱신하면 다음 GET에 바로 반영된다.
구역 저장 `PUT /dashboard/zones`의 바닥 좌표 형식과 If-Match 계약은 바뀌지 않는다.
보정 변경 시 프론트는 매핑을 다시 읽고 기존 구역과 사진의 정합성을 확인해야 한다.
이 조회는 저장 구역·설정 revision을 수정하지 않는다.

| 상태 | 의미 |
| --- | --- |
| 404 | 해당 조건의 지도 설정 또는 세션·프로필의 카메라 보정 없음 |
| 409 | 역행렬 계산 불가·유한하지 않은 보정값, 또는 카메라 영상 크기가 서로 다르거나 양수가 아님 |
| 422 | 조건 일부만 전달, 잘못된 프로필·알고리즘 등 기존 조건 검증 실패 |
| 503 | 조건 생략 시 서버 기본 조건 미설정 |

기존 JSON은 공통 `image_size`를 하나만 가지므로 카메라별 해상도가 다르면 409로 거절한다.
임의 지도 범위나 좌표계·보정값으로 대체하지 않는다.
