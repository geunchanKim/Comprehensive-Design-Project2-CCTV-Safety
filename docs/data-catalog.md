# 데이터 목록 (Data Catalog)

프로젝트에서 만들거나 쓴 데이터가 **무엇이고, 어디에 있고, 무엇에 썼는지** 정리한 문서입니다.
녹화와 라벨 사진에는 팀원 얼굴이 나오므로 저장소에는 올리지 않습니다. 이 문서에는 위치와 설명만 적습니다.

## 1. 한눈에 보기

| 데이터 | 위치 | git | 얼굴 | 쓴 곳 |
| --- | --- | --- | --- | --- |
| 10/14 DIY실 녹화 | `ai/runs/real/classroom/` | ❌ | 있음 | 위치 추정 실험, 탐지 라벨 세트 |
| 11/25 DIY실 녹화 | `ai/runs/real/classroom-1125/` | ❌ | 있음 | 보호구 v2 학습·평가, 시연 재생 |
| 11/25 복도 녹화 | `ai/runs/real/corridor-1125/` | ❌ | 있음 | 복도 동작 확인 |
| 탐지·전송 기록 | `ai/runs/edge/<session_id>/` | ❌ | 없음 | 속도·끊김 분석 |
| 탐지 묶음 (pack) 27개 | [`ai/eval/packs/`](../ai/eval/packs/) | ✅ | 없음 | 자동 실험·품질 검사 |
| 10/14 위치 정답 | [`ai/runs/gt/classroom-1014-v2/`](../ai/runs/gt/classroom-1014-v2/) | ✅ | 없음 | 실측 pack의 정답 |
| 카메라 보정 결과 | [`ai/calibration/output/`](../ai/calibration/output/), [`results/`](../ai/calibration/results/) | ✅ | 없음 | 바닥 위치 계산 |
| 사람·의자 라벨 세트 | `~/datasets/classroom-det-v1/` | ❌ | 있음 | 탐지 오탐률 측정 |
| 보호구 학습 데이터 | `~/datasets/ppe-crops-*/` | ❌ | 있음 | 보호구 모델 학습 |
| 보호구 모델 v1·v2 | `ai/runs/ppe_v1/`, `ai/runs/ppe_v2/` | ❌ | 없음 | 안전모·조끼 판별 |

- `~/datasets/`와 git에 없는 `ai/runs/` 폴더는 **작업한 컴퓨터의 위치**입니다. 저장소를 새로 받으면 비어 있습니다.
- `.gitignore`가 `ai/runs/`와 `ai/calibration/output/`을 막고 있지만, 위치 정답과 보정 결과는 실험 재현에 필요해 예외로 올렸습니다.

## 2. 실제 촬영 녹화

카메라 2대(cam1·cam2)의 사진과 시각 기록입니다. 폴더는 `<촬영>/s<장면>/t<시도>/` 구조입니다.

| 촬영 | 장소 | 장면 | 크기 | 자세한 기록 |
| --- | --- | --- | --- | --- |
| 10/14 | DIY실 | s1~s10, 녹화 15개 | 약 6.9GB | [10/14 회의록](meeting-notes/261014-meeting-notes.md) |
| 11/25 | DIY실 (4.5m × 6m) | s20~s30 | 약 7.1GB | [11/25 촬영 결과](shoot-results-1125.md) |
| 11/25 | 복도 (2.5m × 15m) | s40·s41 | 약 0.9GB | [11/25 촬영 결과](shoot-results-1125.md) |

쓸 때 주의할 점:

- **10/14 녹화의 이름은 `classroom`이지만 촬영 장소는 DIY실입니다.** 회의록 등 예전 문서에는 "강의실"로 적힌 곳도 있습니다. 11/25 DIY실과 같은 방이므로 촬영 장소는 DIY실과 복도, 두 곳입니다.
- 복도 s41 t2는 `corridor-1125/s42/t1` 폴더에 있고, 24초에서 녹화가 멈췄습니다. `s41/t1`과 `s43/t1`은 녹화 시작에 실패해 쓸 사진이 없습니다.
- 11/25 s20은 t1 대신 **t2**를 씁니다. t1은 cam1이 움직인 문제로 위치가 0.6~1m 틀려 버린 시도입니다. 버린 시도는 촬영 결과 문서의 장면별 표에 표시돼 있습니다.
- 촬영 때 장비 대신 의자를, 공사용 안전모 대신 자전거 헬멧을 썼습니다.

## 3. 탐지 묶음 (pack)

녹화나 Unity 장면에서 뽑은 **탐지 결과·정답·보정 값**입니다. 영상이나 사진은 들어 있지 않습니다.

| 종류 | 개수 | 이름 | 정답 |
| --- | --- | --- | --- |
| 실측 | 15개 | `real-s1-t1` ~ `real-s10-t1` | 사람이 서 있던 위치. 정지 프레임 총 50개만 채점 |
| Unity | 12개 | `s1`~`s4`와 변형 | 모든 프레임 |

Unity 변형 이름:

- `-ankle`: 바닥 위치를 박스 아래쪽 대신 발목으로 계산
- `-lr`: 왼쪽·오른쪽 발목을 따로 담아 `s2`·`s4`를 다시 뽑은 묶음
- `-lr-late1`: `-lr`에서 cam2를 한 프레임(100ms) 늦게 만든 묶음. 시간차 실험용

pack마다 들어 있는 `meta.json`에 원본 세션, 탐지 모델, 신뢰도 기준이 적혀 있습니다.

## 4. 카메라 보정

| 파일 | 내용 |
| --- | --- |
| `results/cam1_intrinsics.json`, `cam2_intrinsics.json` | 카메라 렌즈 값 (ChArUco) |
| `output/calib-classroom-1014-2x2b.json` | 10/14 DIY실. 논문 최종 값이며 실측 pack 15개가 사용 |
| `output/calib-classroom-1125.json` | 11/25 DIY실 최종 (calib3) |
| `output/calib-classroom-1125-calib2.json` | 11/25 DIY실, 최종 전 단계 (calib2). s20 t1을 찍을 때 쓴 값 |
| `output/calib-corridor-1125.json` | 11/25 복도 |

같은 이름의 `.report.json`은 보정 검증 기록입니다. 만드는 방법은 [카메라 캘리브레이션 도구](../ai/calibration/README.md)에 있습니다.

## 5. 라벨·학습 데이터

| 이름 | 규모 | 내용 | 자세한 기록 |
| --- | --- | --- | --- |
| `classroom-det-v1` | 사진 90장 (사람 213, 의자 114) | 10/14 녹화에서 뽑아 사람이 상자를 확인한 채점용 라벨 | [탐지 오탐률 라벨 세트](specs/detection-label-set.md) |
| `ppe-crops-v1` | 학습 1,892 / 검증 464 | Construction-PPE에서 사람 영역만 자른 것 | [보호구 데이터셋](specs/ppe-dataset.md) |
| `ppe-crops-site1125` | 학습 911 / 검증 258 | 11/25 녹화에서 자른 것 (자전거 헬멧·야구모자·맨머리) | [보호구 데이터셋](specs/ppe-dataset.md) |
| `ppe-crops-v2` | 학습 2,803 | 위 두 개를 합친 v2 학습 설정 | [보호구 데이터셋](specs/ppe-dataset.md) |

- 11/25 **s20~s22는 평가용**이라 학습에 넣지 않았습니다. 다시 학습할 때도 빼야 v1·v2와 비교할 수 있습니다.
- 시연에는 `ppe_v2`의 **`last.pt`**를 씁니다. `best.pt`는 자전거 헬멧을 거의 배우기 전 모델입니다.

### 외부 데이터

| 데이터 | 쓴 곳 | 라이선스 |
| --- | --- | --- |
| [Construction-PPE](https://docs.ultralytics.com/datasets/detect/construction-ppe) | 보호구 v1·v2 학습 | [보호구 데이터셋](specs/ppe-dataset.md#데이터셋) 참고 |
| [SH17](https://github.com/ahmadmughees/SH17dataset) | 보호구 평가용으로 계획. 저장소에 측정 결과는 없음 | CC BY-NC-SA 4.0 |

## 6. 다룰 때 규칙

1. 녹화, 라벨 사진, 사람 영역 사진은 **git에 올리지 않고 팀 드라이브로만** 공유합니다.
2. 화면을 캡처해 문서에 넣을 때는 얼굴이 보이지 않는지 확인합니다.
3. 카메라 비밀번호, 토큰, 드라이브 링크는 문서에 적지 않습니다.
4. 새 pack을 올리기 전에 폴더 안에 사진이나 영상이 없는지 확인합니다.
5. 새 데이터를 만들면 이 문서의 1번 표에 한 줄을 추가합니다.
