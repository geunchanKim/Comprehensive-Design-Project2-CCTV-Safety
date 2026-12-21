<div align="center">

![CCTV Safety — 두 카메라 기반 위치 추정과 안전 관제](docs/assets/readme-hero.svg)

### 일반 IP 카메라 2대로 작업자의 실제 바닥 위치를 추정하는 산업현장 안전 모니터링 시스템

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white&style=flat-square)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white&style=flat-square)](https://fastapi.tiangolo.com/)
[![YOLO](https://img.shields.io/badge/YOLO-11-111F68?style=flat-square)](https://github.com/ultralytics/ultralytics)
[![React](https://img.shields.io/badge/React-TypeScript-149ECA?logo=react&logoColor=white&style=flat-square)](frontend/)
[![Unity](https://img.shields.io/badge/Unity-Simulation-000000?logo=unity&logoColor=white&style=flat-square)](unity-sim/)
[![CI](https://github.com/geunchanKim/Comprehensive-Design-Project2-CCTV-Safety/actions/workflows/ci.yml/badge.svg)](https://github.com/geunchanKim/Comprehensive-Design-Project2-CCTV-Safety/actions/workflows/ci.yml)
![Research](https://img.shields.io/badge/status-research_prototype-38B2AC?style=flat-square)

[**현재 상태**](#현재-상태) · [**연구 배경**](#연구-배경) · [**주요 기능**](#주요-기능) · [**시스템 구조**](#시스템-구조) · [**실험 결과**](#실험-결과) · [**빠른 시작**](#빠른-시작) · [**실험 재현**](#실험-재현) · [**문제 해결**](#문제-해결) · [**다음 단계**](#진행-상황과-다음-단계) · [**문서 모음**](#문서-모음)

</div>

---

## 한눈에 보기

CCTV Safety는 두 대의 **TP-Link Tapo C200** 영상에서 작업자를 탐지하고, 서로 다른 화면의 동일인을 연결해 실제 바닥 좌표를 계산합니다. 한 카메라에서 작업자가 가려진 경우에는 이전 이동 경로를 이용해 위치 소실을 보완하고, 추정 좌표로 작업자와 장비 사이의 거리 및 충돌 위험을 판단합니다.

[로고 기반 전체 시스템 구조도 보기](#시스템-구조)

| 읽는 목적 | 바로 가기 |
| --- | --- |
| 기능 시연 영상 보기 | [지능형 CCTV 기반 산업현장 안전관제 시스템 · 기능 시연](https://youtu.be/sqQFrhC3E48) |
| 현장 관측과 통합 시험의 성과·한계 확인 | [11/25 현장 결과](#11월-25일-현장-촬영-결과) · [12/2 통합 검증](docs/test-results/2026-12-02-midnight-summary.md) |
| 실행 환경을 준비하고 결과 재현 | [빠른 시작](#빠른-시작) · [저장된 pack 평가](#실험-재현) |
| 코드 변경 뒤 성능 악화 확인 | [자동 품질 검사](#배포-후-자동-품질-검사) |
| API 계약·회의 기록 찾기 | [문서 모음](#문서-모음) |
| 시기별 변경과 원본 PR 확인 | [변경 기록](CHANGELOG.md) |

## 현재 상태

**문서 확인: 2026-12-21 · main `be43880` 기준.** 카메라 탐지·추적, 위치·구역·보호구 상태, 경고 팝업·조치 저장과 흐린 영상 중계가 연결되어 있습니다. 아래 시험 수치는 12월 2일 통합 테스트 기록이며, 문서 확인일에 새로 측정한 결과가 아닙니다.

[v1.0 변경 기록](CHANGELOG.md#v10--2026-12-20)에는 최종 제공 기능과 알려진 한계를 정리했습니다. 12/9 최종 발표에서는 11/25 녹화를 재생해 동일인 추적, 근접 경고, 보호구, 위험구역 설정·침입을 시연했습니다. 실시간 카메라 시험 및 논문의 정지 장면 평가와는 범위가 다릅니다.

| 영역 | 현재 제공 | 확인 범위·한계 |
| --- | --- | --- |
| 엣지 | 객체·포즈·보호구 탐지, ByteTrack 추적, heartbeat, 영상 흐림·박스·번호 표시 | 녹화 재생 10개 시험의 탐지 묶음 실패 0건; 실시간 카메라 시험과 구분 |
| 서버·DB | 카메라 간 매칭, 위치 추정, 거리·구역 분석, 보호구 상태, 경고·조치·구역 저장 | 세션 섞임·경고 시간 겹침·서버 5xx 0건; 거리·가림·보호구 판정 한계 존재 |
| 관제 화면 | HTTP polling, 평면도·추적, 카메라 영상, 위험 팝업·경고음·조치, 구역 설정 | 이벤트 기록 화면은 자리만 있으며 CSV 내보내기는 서버 API로 제공 |
| 영상 중계 | 엣지의 흐린 JPEG를 별도 중계에서 MJPEG로 전달, HTTPS·용도별 토큰 인증 | 9·10번 영상 시험에서 카메라마다 168장 전송, 실패 0건; 분석 서버·DB와 독립 |

[12월 2일 종합 결과](docs/test-results/2026-12-02-midnight-summary.md)는 11월 25일 녹화를 새 세션으로 재생한 결과입니다. 사람·의자를 사용했으며 지게차·중장비는 시험하지 않았습니다. 테스트 뒤 위험 단계 해제 시 팝업·경고음을 종료하고 영상 연결을 재시도하는 프론트 수정이 반영됐으나, 해당 문서의 화면 결과는 수정 전 기준입니다.

실시간 `POST /detections`의 알고리즘은 `LIVE_ALGORITHM`으로 선택하며 기본값은 `baseline`입니다. `IMPROVED_FEATURES=cdfg`만으로 실시간 알고리즘이 바뀌지는 않습니다. 전체 위험 분석 기본값은 `false`이고 시연 서버의 별도 override와 구분합니다.

### 실험 결과 요약

<table>
  <tr align="center">
    <td width="25%"><strong>107 / 107</strong><br><sub>위치 추정 성공</sub></td>
    <td width="25%"><strong>96.3%</strong><br><sub>15 cm 이내</sub></td>
    <td width="25%"><strong>7.05 cm</strong><br><sub>평균 바닥 오차</sub></td>
    <td width="25%"><strong>9 / 9</strong><br><sub>가장자리 복원</sub></td>
  </tr>
</table>

| 지표 | 기준 방법 | 제안 방법 `C+M` | 개선 |
| --- | ---: | ---: | ---: |
| 위치 추정 성공 | 91/107 (85.0%) | **107/107 (100%)** | **+16명** |
| 바닥 오차 15 cm 이내 | 84.1% | **96.3%** | **+12.2%p** |
| 평균 오차 | 7.26 cm | **7.05 cm** | −0.21 cm |
| 화면 가장자리 성공 | 0/9 | **9/9** | **전원 복원** |

> 성공률은 YOLO의 분류 정확도가 아니라, 추정 위치가 정답 좌표에서 50 cm 이내였던 **최종 바닥 위치 추정 성공률**입니다.

### 세 가지 핵심 접근

| 렌즈 왜곡 보정 | 카메라 간 동일인 매칭 | 폐색 상황 보완 |
| --- | --- | --- |
| ChArUco로 내부 파라미터와 왜곡 계수를 추정해 화면 가장자리 좌표를 보정합니다. | 발 위치를 좌표 평면에 투영하고 헝가리안 알고리즘으로 두 화면의 작업자를 1:1 연결합니다. | 한 카메라에서 놓친 작업자는 기존 궤적의 예측 위치를 이용해 일시적인 위치 소실을 막습니다. |

> **관련 논문**<br>
> 「IP 카메라 기반 사람 위치 추정에서 렌즈 캘리브레이션과 매칭 알고리즘의 효과 분석」<br>
> 아래 실험 결과는 실제 CCTV 정지 장면의 위치 추정 평가입니다. 관제 종단 검증과 평가 범위가 다릅니다.

### 11월 25일 현장 촬영 결과

DIY실과 복도에서 사람·의자를 사용해 위치 추정, 거리 경고와 보호구 판별을 확인했습니다. 아래는 [현장 촬영 기록](docs/shoot-results-1125.md)의 관측 요약이며, 정답 라벨로 채점한 논문의 107명 위치 추정 결과와는 별도입니다.

| 확인 항목 | 현장 관측 |
| --- | --- |
| 위치·매칭 | 정지 장면의 사람 매칭은 대체로 유지됐고 가까운 줄·가운데 위치 오차는 10 cm 안쪽으로 관측됨. 먼 줄에서는 약 −0.3~+0.35 m 차이 발생 |
| 거리 경고 | s24·s25 t3·s29에서 경고 단계 변화를 확인. 실제보다 거리를 5~10 cm 멀게 계산해 주의 누락·위험 단계 미진입 사례 발생 |
| 의자·보호구 | 의자의 방향·가림에 따라 검출과 경고가 끊겼으며, 자전거 헬멧은 미판단 사례가 많았음 |
| 전송·녹화 | 테더링 지연과 추적 번호의 클래스 변경에 따른 409로 일부 촬영이 누락·중단됨. 클래스 변경 대응은 엣지 #122·서버 #123에서 후속 반영 |

촬영 조건과 제외한 시도는 [11/25 상세 결과](docs/shoot-results-1125.md), 이후 같은 녹화를 새 세션으로 재생한 통합 검증은 [12/2 종합 결과](docs/test-results/2026-12-02-midnight-summary.md)를 참고하세요. 현장 관측 당시의 문제와 후속 수정의 검증 범위는 각 기록을 기준으로 구분합니다.

## 연구 배경

한 대의 CCTV에서 얻은 2D 화면 좌표만으로는 작업자와 장비 사이의 실제 거리를 계산하기 어렵습니다. 카메라를 두 대 사용해도 광각 렌즈의 왜곡은 화면 가장자리 좌표를 밀어내고, 가림과 밀집은 동일 작업자 대응을 어렵게 만듭니다. 이 프로젝트는 고가의 전용 센서 없이 일반 IP 카메라와 컴퓨터 비전만으로 이 문제를 해결할 수 있는지 검증합니다.

연구에서 확인하려는 질문은 두 가지입니다.

1. ChArUco 보드로 렌즈를 캘리브레이션하면 화면 가장자리의 카메라 간 매칭 실패가 해결되는가?
2. 좌표 평면 매칭·추적과 폐색 보완은 가림과 밀집 상황의 추정 실패를 해결하는가?

기존 다중 시점 연구는 대부분 왜곡이 이미 보정된 카메라를 전제로 합니다. 본 연구는 일반 IP 카메라 환경에서 **렌즈 캘리브레이션(C)**과 **매칭 알고리즘(M)**의 효과를 분리하기 위해 `기본`, `C`, `M`, `C+M` 네 조건을 동일한 녹화·탐지 결과로 비교했습니다.

> Unity는 초기 파이프라인 개발과 반복 가능한 가상 데이터 생성에 사용했습니다. 논문의 정량 결과는 렌즈 왜곡과 센서 노이즈가 포함된 **실제 촬영 영상**으로 산출했습니다.

## 주요 기능

| 영역 | 구현 내용 | 상태 |
| --- | --- | :---: |
| **탐지** | YOLO11n 객체 탐지, YOLO11n-pose 발목 추출 | 구현 |
| **추적** | 카메라별 ByteTrack, 바닥 좌표 기반 통합 ID | 구현 |
| **입력** | Unity 폴더·영상·웹캠·Tapo RTSP 스트림, 동시 녹화 | 구현 |
| **캘리브레이션** | Unity 파라미터 변환, ChArUco·ArUco 실측 보정 | 구현 |
| **매칭** | 렌즈 왜곡 보정, 에피폴라 제약, 좌표 평면 기반 1:1 대응 | 구현 |
| **위치 추정** | 발목 삼각측량, 폐색 보완(단일 카메라 투영) | 구현 |
| **안전 판단** | 거리·구역 판정, 보호구 상태, 경고 저장·확인·조치 | 구현 · 전체 위험 분석 기본 비활성 |
| **평가** | 2×2 조건별 성공률·오차·통계 검정 자동 분석 | 구현 |
| **관제 화면** | 평면도·추적, 카메라 영상·경고 팝업, 구역 설정 | 구현 · 녹화 재생 통합 검증 |
| **영상 중계** | 엣지 영상 흐림·오버레이, 별도 HTTPS·토큰 인증 중계 | 구현 · 분석 서버·DB와 독립 |

## 시스템 구조

![로고 기반 시스템 구조: Tapo C200 두 대에서 엣지 탐지·추적, FastAPI 분석·PostgreSQL 저장 및 React 관제로 연결; 흐린 영상은 별도 Video Relay를 경유](docs/assets/system-architecture.png)

입력 동기화와 객체·포즈·보호구 탐지는 **AI Edge**에서, 카메라 간 매칭·좌표 추정·거리·구역 분석과 상태 저장은 **FastAPI·PostgreSQL**에서 수행합니다. **React·TypeScript 관제 화면**은 REST API를 HTTP polling으로 조회하며 평면도·추적, 카메라 영상·경고 팝업과 구역 설정을 제공합니다. SSE는 서버에서 제공하지만 현재 화면 연결은 polling입니다.

영상은 **AI Edge → Video Relay → Web Dashboard**의 별도 경로입니다. 엣지에서 전체 화면을 흐리게 한 뒤 박스·번호를 표시하고 JPEG를 HTTPS·업로드 토큰으로 전송합니다. 관제 화면은 보기 토큰을 사용하는 서버 측 프록시를 통해 MJPEG를 받습니다. 중계는 카메라별 최신 이미지만 메모리에 유지하며 분석 서버·DB를 거치거나 영상을 영속 저장하지 않습니다. 인증 토큰을 브라우저 번들·URL에 넣지 않습니다. 연결 설정은 [영상 중계 안내](video-relay/README.md)를 참고하세요.

관제 기능은 **Live Monitoring / Floor Map & Tracks / Camera Video & Alert Popup / Zone Settings**입니다. 이벤트 기록 페이지는 아직 자리만 있으며, CSV 내보내기는 서버의 `GET /sessions/{session_id}/results.csv` API로 제공합니다.

| 단계 | 처리 내용 |
| --- | --- |
| 1. 입력 동기화 | 두 카메라의 수신 시각 차이가 50 ms 이내인 프레임을 한 쌍으로 구성 |
| 2. 탐지·추적 | YOLO11n으로 사람을 탐지하고 ByteTrack으로 카메라별 궤적 유지 |
| 3. 발 위치 추출 | YOLO11n-pose의 양 발목 중간점을 사용하고, 검출 실패 시 bbox 하단 중앙으로 대체 |
| 4. 동일인 매칭 | 왜곡 보정 후 에피폴라·좌표 평면 조건과 헝가리안 알고리즘으로 1:1 대응 |
| 5. 바닥 위치 추정 | 두 시점 삼각측량을 기본으로 사용하고, 한 시점 가림은 기존 경로에 한해 보완 |
| 6. 상태·안전 판단 | 칼만 필터로 통합 ID와 속도를 유지하고 거리·구역·보호구 상태와 경고 계산 |
| 7. 관제·설정 | REST API polling으로 평면도·추적·경고 조회, 조치 저장 및 구역 설정 |
| 8. 영상 전달 | 엣지에서 흐림·오버레이 처리한 영상을 별도 Video Relay를 거쳐 화면에 전달 |
| 9. 성능 평가 | 실제 영상은 실측 좌표, Unity 영상은 자동 생성된 Ground Truth와 비교 |

<details>
<summary><strong>매칭·폐색 보완 세부 기준</strong></summary>

- 기준 방법은 에피폴라 거리 50 px 이내이고 삼각측량한 발 높이가 허용 범위에 있는 쌍을 연결합니다.
- 개선 방법은 두 카메라의 발 위치를 좌표 평면에 각각 투영한 뒤, 가까운 후보를 1:1로 연결합니다.
- 양쪽 카메라에 보이면 삼각측량합니다. 한쪽에만 보이면 해당 카메라의 시선을 평면에 투영하고, 기존 경로의 예측 위치에서 0.8 m 이내일 때만 보완합니다.
- 단일 카메라 보완은 일시적인 위치 소실을 막는 기능이며, 새로운 경로를 생성하지 않습니다.

</details>

## 실험 결과

> 아래 내용은 논문 「IP 카메라 기반 사람 위치 추정에서 렌즈 캘리브레이션과 매칭 알고리즘의 효과 분석」의 실험 결과입니다.

![2×2 조건별 위치 추정 성능](docs/assets/benchmark-results.svg)

### 실험 구성

| 항목 | 내용 |
| --- | --- |
| 카메라 | TP-Link Tapo C200 2대, RTSP 1920×1080, 30 fps |
| 설치 높이 | 약 1.9 m, 1.8 m (서로 다른 방향) |
| 실험 공간 | 실내 4 m × 4 m 바닥, 1 m 간격 십자 마커 25개(5×5), 원점은 ArUco ID 0 |
| 데이터 | 10개 시나리오, 15회 녹화, 십자 마커 위 정지 장면 50개 |
| 평가 대상 | 사람 107명 |
| 성공 판정 | 정답 위치와 1:1 매칭 후 50 cm 이내 (십자 간격의 절반) |
| 통계 검정 | Wilcoxon 부호순위 검정, ±2 cm 범위 TOST 동등성 검정 |

렌즈 캘리브레이션(`C`)과 매칭 알고리즘(`M`)의 효과를 분리하기 위해 네 조건을 비교했습니다. 모든 조건은 같은 녹화와 검출 결과를 첫 프레임부터 순서대로 처리합니다.

| 조건 | 렌즈 캘리브레이션 | 매칭 알고리즘 |
| --- | :---: | :---: |
| 기본 | X | X |
| C | O | X |
| M | X | O |
| C+M | O | O |

- **렌즈 캘리브레이션**: ChArUco 보드로 초점거리·주점·왜곡 계수를 추정하고, 검출한 발 위치를 왜곡이 없을 때의 위치로 보정합니다. 사용한 카메라는 왜곡으로 밀려나는 거리가 영상 중심에서 약 4 px, 모서리에서 100 px를 넘습니다.
- **매칭 알고리즘**: 좌표 평면 매칭, 칼만 필터 기반 좌표 평면 추적, 폐색 보완으로 구성합니다.

### 조건별 결과

| 지표 | 기본 | C | M | C+M |
| --- | ---: | ---: | ---: | ---: |
| 추정 성공률 (%) | 85.0 | 93.5 | 100 | **100** |
| 평균 오차 (cm) | 7.26 | 6.89 | 8.39 | 7.05 |
| P90 오차 (cm) | 12.2 | 11.7 | 13.3 | 11.8 |
| 15 cm 이내 (%) | 84.1 | 90.7 | 91.6 | **96.3** |

<details>
<summary><strong>영상 위치별 상세 결과와 해석</strong></summary>

### 영상 내 위치별 결과

주점에서 정답 지점까지의 정규화 거리(0: 중심, 1: 모서리)로 구간을 나누고, 두 카메라 중 큰 값을 사용했습니다.

| 구간 | 지표 | 기본 | C | M | C+M |
| --- | --- | ---: | ---: | ---: | ---: |
| 가운데 (< 0.5, 60명) | 추정 성공 (명) | 53 | 53 | 60 | 60 |
| | 평균 오차 (cm) | 7.09 | 6.05 | 7.12 | 6.37 |
| 바깥쪽 (0.5~0.7, 38명) | 추정 성공 (명) | 38 | 38 | 38 | 38 |
| | 평균 오차 (cm) | 7.49 | 7.52 | 7.48 | 7.50 |
| 가장자리 (≥ 0.7, 9명) | 추정 성공 (명) | 0 | 9 | 9 | 9 |
| | 평균 오차 (cm) | — | 9.17 | 20.68 | 9.71 |

### 결과 해석

- **렌즈 캘리브레이션 → 가장자리 매칭 실패 해결.** 십자 마커 재투영 오차가 cam1 13.6 → 5.9 px, cam2 6.6 → 5.0 px로 줄었습니다. 가장자리 9명의 에피폴라 거리는 55~96 px에서 0.3~13.8 px로 줄어 기준 50 px 안에 들어왔고, 9명 모두 매칭에 성공했습니다(성공률 85.0% → 93.5%).
- **매칭 알고리즘 → 폐색·밀집으로 인한 추정 실패 해결.** 기준 방법이 놓친 16명을 추가로 추정해 107명 전원의 위치를 구했습니다. 가장자리 9명과 밀집 장면 1명은 좌표 평면 매칭으로, 6명은 폐색 보완으로 찾았습니다. 기준 방법이 추정한 91명의 오차는 7.26 cm와 7.22 cm로 실질적으로 같았습니다(TOST p < 0.001).
- **두 방법의 결합 → 서로의 한계 보완.** 매칭 알고리즘만 쓰면 왜곡을 보정하지 않은 가장자리 오차가 20.68 cm로 컸지만, 렌즈 캘리브레이션을 더하면 9.71 cm로 줄었습니다. 같은 107명의 평균 오차도 8.39 → 7.05 cm로 감소했습니다(Wilcoxon p = 0.031).

> **매칭 알고리즘은 추정 가능한 대상을 늘리고, 렌즈 캘리브레이션은 특히 화면 가장자리의 정확도를 회복합니다.** 가운데 구간에서 캘리브레이션으로 줄어든 약 1 cm는 통계적 차이가 있었지만(Wilcoxon p = 0.034), ±2 cm 동등성 범위 안에서는 실질적으로 같은 수준이었습니다(TOST p = 0.020).

</details>

### 한계

- 가장자리 결과는 두 십자 마커 위의 9명에 한정됩니다.
- 평가는 한 장소의 정지 장면에서만 수행했으며, 보행 장면의 실시간 위치 정확도와 추적 성능 평가는 향후 과제입니다.

## 빠른 시작

> 아래 명령 블록은 각각 **저장소 루트에서 시작하는 새 터미널**을 기준으로 작성했습니다.

### 실행 경로 선택

| 목적 | 권장 경로 | 필요한 구성 |
| --- | --- | --- |
| 파이프라인을 빠르게 확인 | [Unity 샘플 Dry Run](#3-서버-없이-먼저-확인하기) | Python, 모델 가중치, Unity 출력 폴더 |
| API·DB까지 통합 실행 | [Docker Compose 실행](#4-백엔드와-데이터베이스-실행) | 위 구성 + Docker Desktop |
| 실제 CCTV 연결 | [카메라 캘리브레이션](#실제-카메라-캘리브레이션) | Tapo C200 2대, ChArUco·ArUco 보드 |

### 준비 사항

| 도구 | 필요한 실행 경로 |
| --- | --- |
| Git | 저장소·서브모듈 받기 |
| Python 3.11 이상 | 엣지 탐지, 실험 평가, 백엔드 로컬 테스트 |
| Docker Desktop 및 Docker Compose | API·DB·관제 화면을 Compose로 실행 |
| Node.js 22, npm (CI 기준) | 프론트를 Vite 개발 서버로 실행 |

각 단계의 명령 블록은 **저장소 루트에서 시작**합니다. 앞 단계에서 `ai/`나 `infra/`로 이동했다면 루트로 돌아온 뒤 다음 블록을 실행하세요. 엣지를 실행하는 터미널에서는 2단계에서 만든 Python 가상환경을 활성화합니다. 서버·엣지·프론트를 계속 실행해야 하는 단계는 별도 터미널을 사용합니다.

### 1. 저장소와 서브모듈 받기

```bash
git clone --recurse-submodules https://github.com/geunchanKim/Comprehensive-Design-Project2-CCTV-Safety.git
cd Comprehensive-Design-Project2-CCTV-Safety
```

이미 저장소를 받았다면 저장소 루트에서 `git submodule update --init --recursive`만 실행하면 됩니다.

### 2. AI 환경 준비

```powershell
cd ai
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

기본 모델은 COCO `yolo11n.pt`와 `yolo11n-pose.pt`이며 첫 실행 시 다운로드가 필요합니다. `--model v2`를 선택할 때만 `ai/runs/train_v2/weights/best.pt`가 필요합니다. 직접 학습하려면 데이터셋을 준비한 뒤 `python train.py --version v2`를 실행합니다.

### 3. 서버 없이 먼저 확인하기

Unity 출력 폴더는 아래 구조를 사용합니다.

```text
unity-classroom-01/
├── cam1/000001.jpg
├── cam2/000001.jpg
├── frames.jsonl
└── cameras.json
```

Unity 샘플이 준비되어 있다면 서버를 띄우기 전에 탐지와 메시지 생성까지 먼저 확인할 수 있습니다.

```powershell
cd ai
python edge/unity_reader.py <Unity_출력_폴더> --dry-run --max-frames 10 --save-every 1
```

결과는 `ai/runs/edge/<session_id>/`에 저장됩니다.

Dry Run은 탐지와 메시지 파일 생성을 확인하는 단계입니다. API·DB 저장과 관제 화면 동작은 아래 연결 단계에서 확인합니다.

### 4. 백엔드와 데이터베이스 실행

저장소 루트에서 예시 환경 파일을 복사하고 `infra/.env`의 DB·pgAdmin 비밀번호를 로컬 값으로 바꿉니다. 기존 `.env`가 있다면 유지하고 예시와 차이를 확인합니다.

```powershell
Copy-Item infra/.env.example infra/.env
```

```powershell
cd infra
docker compose up --build
```

- API 상태: <http://localhost:8000/health>
- Swagger UI: <http://localhost:8000/docs>
- pgAdmin: <http://localhost:5050>
- Compose 프론트: <http://localhost:32123>

백엔드 컨테이너는 시작 시 Alembic migration을 head(`0014`)까지 적용합니다. 지도·카메라 캘리브레이션·탐지 입력이 자동 생성되지는 않습니다.

### 5. 백엔드까지 연결해 실행하기

```powershell
cd ai
python edge/unity_reader.py <Unity_출력_폴더> --server http://localhost:8000 --calib auto
```

실행할 때마다 폴더 이름에 `-runN`이 붙은 새 `session_id`가 만들어집니다. 엣지는 두 카메라의 캘리브레이션을 먼저 등록한 뒤 탐지 결과와 정답 좌표를 전송합니다.

### 6. 관제 화면 연결하기

개발 서버를 쓸 때는 저장소 루트의 새 터미널에서 실행합니다. 기존 `frontend/.env`가 있다면 덮어쓰지 않고 필요한 값을 추가합니다.

```powershell
cd frontend
Copy-Item .env.example .env
npm ci
npm run dev
```

`frontend/.env`의 `VITE_BACKEND_URL`을 API 주소로 지정합니다. 프론트는 `/api` 프록시를 통해 요청하며 프록시가 접두사를 제거합니다. Vite가 출력한 로컬 주소로 접속합니다.

| 설정 | 방법 |
| --- | --- |
| 프론트에서 조건 지정 | `VITE_SESSION_ID`, `VITE_CALIBRATION_PROFILE`, `VITE_ALGORITHM` 세 값을 함께 설정 |
| 서버 운영 조건 사용 | 위 세 값 모두 생략하고 `infra/.env`의 `DASHBOARD_SESSION_ID`, `DASHBOARD_CALIBRATION_PROFILE`, `DASHBOARD_ALGORITHM` 지정 |
| 지도 초기 설정 | 같은 조건으로 `PUT /dashboard/configuration`에 map·zones 등록 ([계약](docs/specs/week2-dashboard.md)) |

조건 미설정은 503, 아직 snapshot이 없으면 204입니다. 카메라는 snapshot과 별도 조회하며 heartbeat 기록이 없는 `online=null`은 **상태 미확인**입니다. 현재 화면은 기본 구역 A 하나를 사용하고 `/dashboard/areas`는 제공하지 않습니다.

### 운영 기본값

환경변수 override가 우선합니다. 전체 목록은 [환경변수 예시](infra/.env.example), 실제 적용값은 `/health`에서 확인합니다.

발목 높이 상한은 10/31 합의 기준의 `0.15 m`에서 후속 [PR #143](https://github.com/geunchanKim/Comprehensive-Design-Project2-CCTV-Safety/pull/143)으로 `0.22 m`로 변경됐습니다. 아래 표는 현재 main의 Python·Compose·환경변수 예시 기준입니다. 기존 `.env`에 값을 직접 지정했다면 해당 값이 계속 우선하므로 `/health`의 `ankle_foot_z_max`를 확인하세요. 이 변경을 논문의 107명 실측 결과를 다시 측정한 것으로 해석하지 않습니다.

| 설정 | 기본값 | 의미 |
| --- | --- | --- |
| `ANKLE_FOOT_Z_MIN` / `ANKLE_FOOT_Z_MAX` | −0.1 / **0.22 m** | 삼각측량 발목 높이 범위 |
| `BOX_FOOT_Z_MIN` / `BOX_FOOT_Z_MAX` | −0.35 / 0.2 m | bbox 하단 높이 범위 |
| `MAX_GROUND_DISTANCE_M` | 1.5 m | 개선 매칭 거리 |
| `GROUND_ANKLE_Z_M` / `SINGLE_CAMERA_ANKLE_Z_M` | 0.08 / 0.08 m | 발목 평면 투영 높이; 상자 하단은 0 m |
| `FLOOR_TRACK_GATE_M` | 0.8 m | 바닥 추적 연결 거리 |
| `MAX_SYNC_DELTA_MS` / `MAX_EPIPOLAR_ERROR_PX` | 50 ms / 50 px | 프레임 동기화 / 기준 매칭 허용치 |
| `LIVE_ALGORITHM` | `baseline` | 실시간 탐지 입력에 적용할 알고리즘 |
| `IMPROVED_FEATURES` | `cdfg` | improved 알고리즘의 기능 조합 |
| `WARNING_DISTANCE_M` / `DANGER_DISTANCE_M` | 1.0 / 0.5 m | 주의 / 위험 거리 |
| `ENABLE_RISK_ANALYSIS` | **false** | 전체 위험 분석 활성화는 별도 결정 |

## 실제 카메라 캘리브레이션

실제 CCTV는 ChArUco 보드로 내부 파라미터를 계산하고, 두 카메라가 함께 보는 18 cm ArUco 마커로 공통 월드 좌표계를 설정합니다.

```powershell
cd ai/calibration
pip install -r requirements.txt

python generate_charuco_board.py
python generate_aruco_markers.py
python capture_charuco.py --camera-id cam1
python calibrate_camera.py --camera-id cam1 --images captures/cam1

python capture_images.py --camera-id cam1 --marker-id 0
python detect_aruco.py `
  --camera-id cam1 `
  --session-id cctv-classroom-01-run1 `
  --intrinsics output/cam1_intrinsics.json `
  --images captures/aruco/cam1 `
  --backend-url http://localhost:8000
```

카메라 2도 같은 `session_id`와 움직이지 않은 기준 마커를 사용해야 합니다. 전체 절차는 [실제 카메라 캘리브레이션 안내](ai/calibration/README.md)를 확인하세요.

## API 요약

| Method | Endpoint | 설명 |
| --- | --- | --- |
| `GET` | `/health` | 서버 상태 확인 |
| `GET` | `/health/db` | 데이터베이스 연결 확인 |
| `PUT` | `/cameras/{camera_id}/calibration` | 세션별 카메라 캘리브레이션 등록 |
| `POST` | `/detections` | 동기화된 두 카메라의 탐지 묶음 처리 |
| `POST` | `/ground-truth` | Unity 정답 좌표 저장 |
| `GET` | `/sessions/{session_id}/results.csv` | 세션 결과 CSV 다운로드 (서버 API) |
| `GET` | `/dashboard/snapshot` | 최신 저장 snapshot, 결과 없으면 204 |
| `GET` | `/dashboard/events` | SSE snapshot 전달 |
| `PUT` | `/dashboard/configuration` | 조건별 지도·구역 초기 설정 |
| `GET` / `PUT` | `/dashboard/zones` | 구역 조회·ETag 기반 전체 교체 |
| `GET` | `/dashboard/cameras` | 위치·시야·heartbeat·프레임 상태 |
| `POST` | `/edge/heartbeat` | 탐지 큐와 독립적인 카메라 상태 수신 |
| `GET` | `/alerts` | 활성 경고와 종료된 미확인 danger 조회 |
| `POST` | `/alerts/{alert_id}/ack` | 확인·조치 저장, 성공 204 |

- 월드 좌표는 `[X, Y, Z]`, 단위는 m이며 Z가 높이입니다.
- Unity의 `(x, y, z)`는 엣지에서 `(x, z, y)`로 변환합니다.
- 바운딩 박스(bbox)는 비정규화 픽셀 좌표 `[x1, y1, x2, y2]`입니다.
- 두 프레임의 기본 허용 시간 차이는 50 ms입니다.
- 기본 에피폴라 매칭 허용 오차는 50 px이며 `MAX_EPIPOLAR_ERROR_PX`로 변경할 수 있습니다.

전체 계약과 요청·응답 예시는 [메시지 명세](docs/specs/message-spec.md)와 [탐지·삼각측량 API 문서](docs/detections-api.md)를 참고하세요.

### 경고의 수명과 확인

![경고 ID 유지, 위험 승격 재확인, 종료 후 미확인 위험 보존 흐름](docs/assets/alert-lifecycle.svg)

같은 발생 건은 warning→danger에서도 ID를 유지합니다. 확인했던 warning이 danger로 상승하면 재확인을 요구합니다. **ack는 확인 기록이며 위험 자체를 해제하지 않습니다.** 종료된 미확인 danger는 확인할 때까지 남고 재발하면 새 ID를 부여합니다. ack 204 이후 프론트는 `/alerts`를 다시 조회합니다.

## 테스트

```powershell
pip install -r backend/requirements.txt
python -m pytest --rootdir=. --confcutdir=backend/tests backend/tests -q
python -m pytest --rootdir=. --confcutdir=ai/tests ai/tests -q
```

테스트는 발목·바운딩 박스의 바닥 접점, 왜곡 보정, 사람 매칭, 바닥 평면 투영, 삼각측량, 캘리브레이션 등록, 세션별 객체 ID, 중복·동기화 검증과 정답 좌표 저장을 확인합니다.

GitHub Actions는 `develop`·`main` 브랜치의 push와 PR마다 다음 검증을 자동 수행합니다.

| 작업 | 검증 내용 |
| --- | --- |
| `backend-test` | Python 3.11, SQLite 환경에서 백엔드 테스트 실행 |
| `backend-postgres-test` | PostgreSQL 16 전체 migration·check·0010 왕복과 백엔드 테스트 |
| `edge-test` | AI·평가 코드 문법 검사와 엣지 테스트 실행 |
| `frontend-test` | Node.js 22, `npm ci`, 빌드·린트 |

### 배포 후 자동 품질 검사

`develop` push 또는 수동 실행으로 시작하는 [Deploy 워크플로](.github/workflows/deploy.yml)는 백엔드 테스트 → 배포·응답 확인 → 실험 재전송 → 품질 검사 순으로 진행합니다. PR의 CI와는 별도로, **배포가 끝난 서버**를 대상으로 저장된 pack의 결과가 이전보다 나빠졌는지 확인합니다.

[품질 검사 코드](ai/eval/quality_gate.py)는 사람(`person`)의 `basic/improved` 조건을 우선 사용하고, 해당 조건이 없으면 `basic/baseline`을 선택합니다. 선택한 조건의 이전 실험과 공통으로 존재하는 pack만 비교하며, 현재 [설정 파일](ai/eval/quality_gate.json)의 허용 악화 폭은 다음과 같습니다. 아래 폭을 초과하면 검사 단계가 실패합니다.

| 판정 지표 | 이전 실험 대비 허용 악화 폭 |
| --- | --- |
| 평균 바닥 위치 오차 | +2 cm |
| 위치 맞음률(정답에서 50 cm 이내 1:1 배정 비율) | −2%p |
| 오매칭률 | +2%p |
| ID 변경 횟수 | +2회 |
| 경계 구간을 제외한 경고 놓침 | 증가 허용 없음 |
| 경계 구간을 제외한 경고 오경보 | +2회 |

경고 판정에서는 실제 거리 0.9~1.1 m의 경계 구간을 제외합니다. 전체 경고 놓침·오경보는 참고 지표로 표시하며, 절대 성능 기준은 현재 설정하지 않았습니다. 비교 가능한 이전 실험이나 공통 pack이 없으면 이번 결과를 기준선으로 저장하고, 값이 없는 지표는 악화 여부를 판정하지 않습니다. 따라서 검사 통과만으로 모든 지표의 비교나 실제 현장 검증이 완료됐다고 볼 수는 없습니다.

Actions 실행의 작업 요약에서 검사표와 실험 결과를 확인할 수 있습니다. `experiment-<label>` artifact에는 `gate.md`(검사 결과), `summary.md`(실험 비교표), `trend.csv`·`trend.svg`(결과 추이) 등이 보관됩니다. 검사 실패는 배포 후 발견한 성능 악화를 알리며, 이 워크플로에는 자동 롤백 단계가 없습니다.

이미 생성한 로컬 실험 결과도 저장소 루트에서 검사할 수 있습니다.

```powershell
python ai/eval/quality_gate.py --root ai/runs/experiments --label <실험명>
```

보고서만 생성하려면 `--report-only`를 추가합니다. 이 옵션은 지표가 악화돼도 실패 종료 코드를 반환하지 않으므로 자동 판정 실행과 구분합니다.

실패 시 확인 순서, 과거 결과와 기준 변경 절차는 [품질 검사 안내](docs/quality-gate.md)를 참고하세요. 재현 입력의 종류·위치와 저장소에 포함되지 않은 원본 데이터는 [데이터 목록](docs/data-catalog.md)에서 확인할 수 있습니다.

## 실험 재현

탐지 결과를 압축한 **experiment pack**을 서버에 다시 전송하면 YOLO 추론을 반복하지 않고도 동일 입력으로 위치 추정 알고리즘을 비교할 수 있습니다. 저장소에는 `s1`~`s4`의 bbox·발목 기준 pack이 포함되어 있습니다.

### 1. 로컬 서버 준비

[백엔드와 데이터베이스 실행](#4-백엔드와-데이터베이스-실행)에 따라 API를 실행하고 `/health` 응답을 확인합니다.

### 2. 저장된 pack으로 평가

```powershell
cd ai
python eval/run_experiment.py run `
  --server http://localhost:8000 `
  --packs s1,s2,s3,s4 `
  --label local-baseline
```

### 3. 변경 전후 비교

알고리즘을 수정한 뒤 같은 명령에 `--compare latest`를 추가하면 직전 결과와 현재 결과를 같은 표에서 비교합니다.

두 실행에서 pack·캘리브레이션 조건·알고리즘·평가 허용 오차를 같게 유지하고, 비교하려는 변경만 적용합니다. 아래 예시는 첫 실행과 같은 결과 상위 폴더(`ai/runs/experiments/`)를 사용합니다. 그 사이 다른 실험을 실행했다면 `latest` 대신 비교 대상 결과 폴더를 지정하세요.

```powershell
python eval/run_experiment.py run `
  --server http://localhost:8000 `
  --packs s1,s2,s3,s4 `
  --label local-after-change `
  --compare latest
```

결과는 `ai/runs/experiments/<label>/`에 저장됩니다.

| 결과 파일 | 내용 |
| --- | --- |
| `summary.md` | PR·GitHub Actions 요약에 바로 사용할 수 있는 비교표 |
| `summary.csv` | pack·클래스별 성공 수, 평균·P90 오차, 누락·오매칭률 |
| `meta.json` | 서버 커밋, 설정, 평가 기준과 실행 시각 |
| `<pack>/position_errors.csv` | 객체별 위치 오차와 상세 평가 결과 |

비교 결과를 공유할 때는 두 실험의 `meta.json`과 `summary.csv`를 함께 확인합니다. 실행 이름·서버 커밋·health 설정·pack 목록·평가 기준을 확인할 수 있어, 서로 다른 조건의 수치를 같은 개선 결과로 읽는 일을 줄일 수 있습니다. 기본 위치 성공 판정은 50 cm 이내이며 `--thr`로 바꿀 수 있습니다. 논문의 15 cm 이내 비율과 구분해 적습니다.

> 이 pack 평가는 서버 알고리즘의 반복 비교를 위한 도구입니다. 논문에 제시한 사람 107명의 실제 CCTV 2×2 실험과 Unity pack 평가는 데이터셋과 목적이 다릅니다.

## 문제 해결

| 증상 | 원인 | 해결 방법 |
| --- | --- | --- |
| `가중치 파일이 없어요` | `v2` 모델 파일이 지정 위치에 없음 | `ai/runs/train_v2/weights/best.pt`에 가중치를 두거나 `--model coco`로 먼저 실행 |
| `/health`는 되지만 `/health/db` 실패 | PostgreSQL 미기동 또는 `.env` 접속 정보 불일치 | `infra`에서 `docker compose ps`와 `docker compose logs db backend` 확인 |
| 탐지 전송 시 `404` | 해당 `session_id`의 카메라 캘리브레이션이 없음 | 같은 세션으로 cam1·cam2 캘리브레이션을 먼저 등록 |
| 재전송 시 `409` | 같은 `session_id`와 `pair_id` 또는 frame이 이미 저장됨 | 새 `session_id` 사용. `unity_reader.py`는 기본적으로 `-runN`을 자동 증가 |
| 탐지 전송 시 `422` | 두 프레임의 시간 차이가 50 ms를 초과하거나 요청 형식이 잘못됨 | 프레임 동기화와 `/docs`의 요청 스키마 확인 |
| 가장자리 작업자가 매칭되지 않음 | 왜곡 보정 누락 또는 에피폴라 거리 초과 | ChArUco 보정 적용 여부와 `/health`의 `max_epipolar_error_px` 확인 |
| 결과가 생성되지 않음 | 입력 이미지 누락·손상 또는 서버 요청 실패 | 실행 결과 폴더의 `failed.jsonl`과 `sent_*.jsonl` 확인 |

문제가 계속되면 다음 정보를 함께 확인하면 원인을 빠르게 좁힐 수 있습니다.

```powershell
Invoke-RestMethod http://localhost:8000/health
Invoke-RestMethod http://localhost:8000/health/db
cd infra
docker compose ps
docker compose logs --tail 100 backend
```

## 저장소 구성

```text
.
├── ai/
│   ├── calibration/       # 실제 카메라 캘리브레이션
│   ├── configs/           # YOLO 데이터셋 설정
│   ├── edge/              # 탐지·추적, 입력 처리, 서버 전송
│   ├── eval/              # 재현용 pack, 평가·비교 자동화
│   ├── scripts/           # 데이터 병합·자동 라벨링 도구
│   └── train.py           # YOLO 학습 진입점
├── backend/               # FastAPI, DB 모델, 테스트
├── frontend/              # React·TypeScript 관제 화면, HTTP adapter
├── scripts/               # 데모 실행·리허설·재생 도구
├── docs/                  # 회의 기록, 명세, API 문서
├── video-relay/           # 별도 JPEG·MJPEG 영상 중계, 토큰 인증
├── infra/                 # PostgreSQL·Backend·Frontend Docker Compose
└── unity-sim/             # Unity 시뮬레이터 서브모듈
```

## 진행 상황과 다음 단계

시기별 기능 추가·수정과 관련 PR은 [변경 기록](CHANGELOG.md)에 정리되어 있습니다. 아래 표는 통합·검증의 근거를 찾기 위한 요약입니다.

### 통합과 검증 기록

| 근거 | 확인된 범위 |
| --- | --- |
| [PR #82](https://github.com/geunchanKim/Comprehensive-Design-Project2-CCTV-Safety/pull/82) · [#84](https://github.com/geunchanKim/Comprehensive-Design-Project2-CCTV-Safety/pull/84) · [#83](https://github.com/geunchanKim/Comprehensive-Design-Project2-CCTV-Safety/pull/83) | 엣지 최신성·heartbeat, 프론트 HTTP 연결, 관제 서버 통합 |
| [CI · a16adcb](https://github.com/geunchanKim/Comprehensive-Design-Project2-CCTV-Safety/actions/runs/43593971907) | backend·PostgreSQL·edge·frontend 4개 작업 성공 |
| [Deploy · a16adcb](https://github.com/geunchanKim/Comprehensive-Design-Project2-CCTV-Safety/actions/runs/43593971887) | 자동 배포 워크플로 성공; 실제 화면 종단 검증과 구분 |
| 로컬 병합 검증 | backend 115개, edge 47개 통과 |
| [s10 저장 탐지 재생](docs/benchmarks/2026-11-12-rehearsal-readiness.json) | 822/822쌍, 최소 약 0.616 m, warning 발생·danger 없음 |
| [Unity sc10 서버 계약 검증](docs/specs/dashboard-rehearsal-1112.md) | GT bbox·발목 기반 130쌍, danger·ack·종료 후 보존 검증. YOLO·실제 화면 검증 아님 |

### 최신 통합 검증과 남은 확인

- [12월 2일 종합 결과](docs/test-results/2026-12-02-midnight-summary.md): 녹화 재생 10개 시험, 위험구역·보호구·근접 경고, 4종 조치 저장, 흐린 영상 중계 확인.
- [관제 화면 결과](docs/test-results/2026-12-02-midnight-dashboard.md)와 [DB·서버 결과](docs/test-results/2026-12-02-midnight-server-db.md): 화면과 DB의 확인 범위를 구분해 기록.

### 다음 단계와 완료 판단

| 후속 항목 | 완료를 확인할 근거 |
| --- | --- |
| 팝업·경고음·영상 재연결 | 테스트 후 반영된 수정에 대해 위험 해제·새 위험 발생·중계 중단 및 복구를 실제 화면에서 재검증한 기록 |
| 실시간 카메라 통합 시험 | 녹화 재생과 구분한 카메라→탐지→서버→화면 시험, 입력·서버 설정과 전송 실패·상태 표시 기록 |
| 의자 가림·거리 오차·보호구 미판단 개선 | [11/25 관측](docs/shoot-results-1125.md)과 [12/2 통합 결과](docs/test-results/2026-12-02-midnight-summary.md)의 사례를 같은 입력·조건으로 비교한 개선 전후 결과 |
| 적용 범위 확대 | 여러 장소·보행·화면 가장자리의 정답 좌표 기반 평가와 실제 장비 대상 시험. 기존 사람·의자 시험과 별도로 기록 |

위 항목은 추가 검증 과제입니다. 12/9 발표의 녹화 재생 시연 완료는 [변경 기록](CHANGELOG.md)에 정리돼 있으며, 기능별로 위 조건을 검증했는지는 별도로 확인합니다. 후속 변경은 main 반영 여부와 검증 기록을 함께 확인해 이 표를 갱신합니다.

별도 데모에서 위험 분석을 활성화한 결과를 운영 기본값이나 전체 검증 완료로 해석하지 않습니다. 위의 11월 CI·배포·로컬 테스트 수치는 당시 기록이며 현재 브랜치의 검증 수치가 아닙니다.

## 문서 모음

전체 목록은 [문서 안내](docs/README.md)에서 설계·명세, 촬영·실험, 검증 결과, 개선 기록, 회의록 등으로 찾아볼 수 있습니다. 아래는 자주 찾는 핵심 문서입니다. 실험·검증 기록의 수치와 판정은 각 문서에 적힌 날짜·환경·범위를 기준으로 읽습니다.

| 찾는 내용 | 문서 |
| --- | --- |
| 전체 문서·변경 이력 | [목적별 전체 문서 안내](docs/README.md) · [시기별 변경과 관련 PR](CHANGELOG.md) |
| 시스템 구조·모듈 실행 | [전체 구조도](docs/assets/system-architecture.png) · [AI·엣지 안내](ai/README.md) · [관제 화면 실행](frontend/README.md) · [영상 중계·인증](video-relay/README.md) |
| 실제 카메라 준비 | [캘리브레이션 도구](ai/calibration/README.md) · [촬영 당일 실행표](docs/calibration-day-checklist.md) |
| 11/25 현장 촬영 | [촬영 계획](docs/shoot-plan-1125.md) · [결과·한계·후속 작업](docs/shoot-results-1125.md) |
| 12/2 녹화 재생 통합 검증 | [종합 결과](docs/test-results/2026-12-02-midnight-summary.md) · [관제 화면 결과](docs/test-results/2026-12-02-midnight-dashboard.md) · [DB·서버 결과](docs/test-results/2026-12-02-midnight-server-db.md) |
| 탐지 전송·좌표 계산 | [Unity·Edge·Backend 메시지 명세](docs/specs/message-spec.md) · [탐지·삼각측량 API](docs/detections-api.md) |
| 관제 상태·경고·보호구 | [관제 API·설정](docs/specs/week2-dashboard.md) · [snapshot·경고 상태](docs/specs/dashboard-stream.md) · [보호구 상태](docs/specs/ppe-state.md) · [프론트 연결](docs/specs/frontend-api.md) |
| 위험구역 설정 | [구역 형식·판정](docs/specs/risk-zones.md) · [카메라 사진의 바닥 좌표 변환](docs/specs/floor-mapping.md) |
| 실험 재현·자동 품질 검사 | [pack 평가 순서](#실험-재현) · [배포 후 검사 요약](#배포-후-자동-품질-검사) · [품질 검사 운영 안내](docs/quality-gate.md) |
| 데이터 위치·재현 범위 | [녹화·pack·라벨·모델 목록](docs/data-catalog.md) |
| 협업·회의 기록 | [브랜치·커밋·PR 규칙](CONVENTION.md) · [회의록 폴더](docs/meeting-notes/) · [데모·리허설 인계](docs/specs/dashboard-rehearsal-1112.md) |

## 팀

| 이름 | 주요 역할 |
| --- | --- |
| 김근찬 | AI 탐지 모델, 엣지 파이프라인, 좌표 추정 |
| 조해민 | 백엔드 API, 데이터 처리, 카메라 캘리브레이션 |
| 서성윤 | Unity 가상환경, 데이터 생성, React 관제 화면 |
| 양영준·박주환·김채현 | 프로젝트 자문 및 공동 연구 |
| 손희문 부장 | 산업현장 요구사항 및 환경 자료 자문 |

## 안내

이 프로젝트는 종합설계프로젝트 연구용 프로토타입입니다. 계산 결과는 현장 안전관리자의 판단을 보조하기 위한 것이며, 단독으로 작업자의 안전을 보장하지 않습니다.
