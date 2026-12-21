# 문서 안내

`docs/` 폴더에 쌓인 명세, 실험 기록, 회의록을 **찾는 목적별로** 나눈 안내 페이지입니다.
처음 보는 분은 [프로젝트 README](../README.md)부터 읽고, 필요한 문서를 아래 분류에서 찾으면 됩니다.

## 이렇게 찾으세요

| 알고 싶은 것 | 볼 곳 |
| --- | --- |
| 시스템이 뭘 하고 어떻게 실행하는지 | [1. 처음 시작](#1-처음-시작) |
| 엣지·서버·화면이 주고받는 데이터 형식 | [2. 설계·명세](#2-설계명세) |
| 실제 카메라로 찍은 실험의 계획과 결과 | [3. 촬영·실험](#3-촬영실험) |
| 성능을 숫자로 잰 기록 | [4. 검증·성능 결과](#4-검증성능-결과) |
| 문제를 발견하고 고친 과정 | [5. 개선 기록](#5-개선-기록) |
| 주차별로 무엇을 끝냈는지 | [6. 주차별 진행 기록](#6-주차별-진행-기록) |
| SW 등록 원고 | [7. SW 등록](#7-sw-등록) |
| 회의에서 정한 것 | [8. 회의록](#8-회의록) |

## 1. 처음 시작

프로젝트 소개, 설치·실행 방법, 모듈별 안내.

| 문서 | 내용 |
| --- | --- |
| [프로젝트 README](../README.md) | 프로젝트 소개, 실험 결과 요약, 설치·실행, API 요약 |
| [기능 시연 영상](https://youtu.be/sqQFrhC3E48) | 지능형 CCTV 기반 산업현장 안전관제 시스템의 YouTube 시연 영상 |
| [AI 모듈 안내](../ai/README.md) | 엣지 탐지·추적, 실험 재현, 속도 측정 방법 |
| [카메라 캘리브레이션 도구](../ai/calibration/README.md) | ArUco 마커로 카메라 보정 파일(`cam1.json`, `cam2.json`) 만들기 |
| [관제 화면](../frontend/README.md) | Vite + React 프론트엔드 실행 방법 |
| [영상 중계 서버](../video-relay/README.md) | 두 카메라 최신 화면을 관제 화면에 보내는 별도 중계 서버 |
| [협업 규칙](../CONVENTION.md) | 브랜치·커밋 메시지·PR 규칙 |

## 2. 설계·명세

엣지·Unity·서버·관제 화면 사이의 메시지 형식, API, 판정 규칙. 예시 JSON과 스키마는 `specs/examples/`에 있습니다.

| 문서 | 내용 |
| --- | --- |
| [엣지·Unity·서버 메시지 양식](specs/message-spec.md) | 엣지가 서버로 보내는 탐지 메시지 형식 |
| [탐지·삼각측량 API](detections-api.md) | `POST /detections`, 두 카메라 매칭과 바닥 위치 계산 방식 |
| [2주 차 서버 구현](specs/week2-dashboard.md) | 관제용 snapshot·SSE·위험구역 API와 저장 구조 |
| [대시보드 실시간 메시지](specs/dashboard-stream.md) | snapshot·경고 상태 형식, 경고 저장·확인(ack) 계약 |
| [프론트엔드 API 요청](specs/frontend-api.md) | 관제 화면이 서버에 요청한 항목과 반영 결과 |
| [관제 화면 설계 근거](specs/dashboard-ui-rationale.md) | "경고 없음"과 "못 봄"을 구분하는 감시 상태 표시 이유 |
| [바닥 위험구역 형식](specs/risk-zones.md) | 위험구역 꼭짓점·주의 거리 형식과 침입 판정 |
| [구역 설정용 바닥 변환 API](specs/floor-mapping.md) | 카메라 사진 위 점을 바닥 좌표로 바꾸는 API |
| [엣지 heartbeat](specs/edge-heartbeat.md) | 엣지가 카메라 상태를 1초마다 알리는 계약 |
| [실시간 알고리즘과 경고 연속성](specs/live-alert-continuity.md) | `LIVE_ALGORITHM` 설정, 짧은 끊김에도 같은 경고를 유지하는 규칙 |
| [보호구 판별 방식과 데이터셋](specs/ppe-dataset.md) | 안전조끼·안전모 판별 방식 결정과 학습 데이터 |
| [사람 ID별 보호구 상태](specs/ppe-state.md) | 서버가 사람마다 조끼·안전모 상태를 유지하는 규칙 |
| [보호구 서버 PR 검토안](specs/ppe-state-pr-draft.md) | 보호구 상태 PR(#88)의 검토용 초안 |
| [탐지 오탐률 라벨 세트](specs/detection-label-set.md) | 실제 녹화로 사람·의자 탐지 오탐률을 재기 위한 라벨 기준 |
| 예시·스키마 [`specs/examples/`](specs/examples/) | snapshot·위험구역·보호구 탐지 예시 JSON과 스키마 |

## 3. 촬영·실험

실제 카메라 촬영 준비(캘리브레이션), 촬영 계획, 촬영 결과와 후속 검증.

| 문서 | 내용 |
| --- | --- |
| [촬영 당일 캘리브레이션 실행표](calibration-day-checklist.md) | 마커 크기·배치, 촬영 당일 보정 순서 |
| [11/25 촬영 계획](shoot-plan-1125.md) | DIY실·복도 촬영 장면(s20~s41), 동선, 준비물 |
| [11/25 촬영 결과](shoot-results-1125.md) | 공간·카메라 배치, 장면별 결과, 발견한 문제와 담당 |
| [11/25 의자 가림 후속 검증](specs/chair-occlusion-1125.md) | 의자가 가려질 때 경고가 끊긴 원인 분석과 `CHAIR_HOLD_MS` |
| [촬영 동선 그림](assets/shoot-moves-1125.html) | 11/25 장면별 이동 경로 (HTML) |
| [데이터 목록](data-catalog.md) | 녹화·pack·라벨·보호구 학습 데이터의 위치와 쓰는 법 |

## 4. 검증·성능 결과

날짜별 측정 기록. `benchmarks/`는 재생·연동·속도 측정, `test-results/`는 시연 전 통합 점검 결과입니다.

**측정 기록 (`benchmarks/`)**

| 날짜 | 문서 | 내용 |
| --- | --- | --- |
| 11/01 | [서버 1주 차 로컬 측정](benchmarks/2026-11-01-server-week1-local.md) | 서버 단계별 처리 시간 (100묶음) |
| 11/02 | [엣지 s6 t1 사전 실행](benchmarks/2026-11-02-edge-s6-t1-dry-run.md) | 10/14 녹화 한 장면 재생 점검 |
| 11/02 | [엣지 v6 재생](benchmarks/2026-11-02-edge-v6-replay.md) | 10/14 녹화 15개 실시간 재생 결과 |
| 11/04 | [엣지 v7 재생](benchmarks/2026-11-04-edge-v7-replay.md) | v7 재생 원본 재계산 |
| 11/04 | [v6·v7 비교](benchmarks/2026-11-04-v6-v7-comparison.md) | 두 재생의 처리량·지연 비교 |
| 11/07 | [추적 연결 조회 개선](benchmarks/2026-11-07-track-link-queries.md) | 객체마다 하던 DB 조회를 묶어서 줄인 실험 |
| 11/12 | [로컬 관제 연동 검증](benchmarks/2026-11-12-local-dashboard-validation.md) | PostgreSQL·프론트까지 로컬 종단 검증 |
| 11/13 | [s10 실시간 연동](benchmarks/2026-11-13-s10-live-integration.md) | 데모 API에서 카메라·snapshot·경고 조회 관찰 |
| 11/16 | [보호구 상태 검증](benchmarks/2026-11-16-ppe-state-validation.md) | 서버 보호구 상태 유지·만료 검증 |
| 11/17 | [보호구 경고 검증](benchmarks/2026-11-17-ppe-alerts-validation.md) | 미착용 확정 시 조끼·안전모 경고 저장 |
| 11/17 | [보호구 판별 주기](benchmarks/2026-11-17-ppe-cadence.md) | 엣지 보호구 판별 주기 실측 |

같은 이름의 `.json` 파일은 위 기록의 원본 수치입니다.

**시연 전 점검 (`test-results/`, 12/2)**

| 문서 | 내용 |
| --- | --- |
| [종합 결과](test-results/2026-12-02-midnight-summary.md) | 관제 화면·DB·엣지 결과를 장면 번호별로 합친 것 |
| [관제 화면 결과](test-results/2026-12-02-midnight-dashboard.md) | 화면에서 눈으로 확인한 경고·표시 |
| [서버·DB 결과](test-results/2026-12-02-midnight-server-db.md) | 격리 시연 서버의 경고 기록 조회 |

**그 밖의 측정·합격 기준**

| 문서 | 내용 |
| --- | --- |
| [자동 품질 검사](quality-gate.md) | 배포 후 서버 위치·추적·경고 비교, 실패 대응과 기준 변경 절차 |
| [서버 단계별 처리 시간 측정](specs/server-profiling.md) | `timings_ms`로 느린 구간 찾는 방법 |
| [보호구 연동 녹화 재생](specs/ppe-integration-replay.md) | 엣지→서버→화면 보호구 연결 재생 결과 (v93·v94) |
| [v95 재생 합격 기준](specs/v95-check.md) | 11/25 촬영 전 서버 설정 합격 기준 |

## 5. 개선 기록

발견한 문제, 원인, 고친 방법과 그 근거.

| 문서 | 내용 |
| --- | --- |
| [재계산 실패 시 기존 데이터 보존](recompute-atomicity-improvement.md) | 재계산 도중 실패해도 이전 결과가 지워지지 않게 한 개선 |
| [CSV 결과 조회 메모리 개선](results-export-improvement.md) | 큰 결과를 내려받을 때 메모리 사용을 줄인 개선 |
| [설정 검증·위험 상태 조회 개선](server-hardening-improvement.md) | 잘못된 설정 차단, 위험 상태 조회, 최신 상태 발행 |
| [의자 가림 후속 검증](specs/chair-occlusion-1125.md) | 가림 중 경고 끊김 원인과 유지 시간 설정 |
| [실시간 알고리즘과 경고 연속성](specs/live-alert-continuity.md) | 짝 끊김·경고 반복 생성 문제(#105) 해결 |

## 6. 주차별 진행 기록

주차·스프린트마다 남긴 마무리 검토, 인계, 현황 문서.

| 시기 | 문서 | 내용 |
| --- | --- | --- |
| 11월 1주 | [1주 차 담당자 회신 반영](specs/week1-integration.md) | AI·Unity·대시보드 회신을 모아 1주 차 범위 확정 |
| 11월 1주 | [1주 차 리뷰 후속](specs/week1-followup.md) | 리뷰 후 남은 이슈와 서버 설정 확인 |
| 11월 1주 | [1주 차 마무리 검토](specs/week1-closeout.md) | 1주 차에 끝낸 것과 2·3주 차로 넘긴 것 |
| 11월 1주 | [11월 1주 차 서버 작업 현황](week1-server-status.md) | 서버 계측·측정 준비 작업 |
| 11/12 | [서버 리허설 인계](specs/dashboard-rehearsal-1112.md) | 데모 실행 방법과 완료 판정 기준 |
| 11/14 | [SW 등록 스프린트 서버 체크](specs/sw-sprint-1112-status.md) | 11/12~11/15 계획 대비 서버 진행 상황 |
| 11/25 | [서버 담당 마무리 기록](specs/server-closeout-1125.md) | 11/25 촬영 전후 서버 쪽 정리 |

## 7. SW 등록

SW 등록 명세서의 파트별 원고와 통합본.

| 문서 | 내용 |
| --- | --- |
| [통합 명세서 원고](specs/sw-registration-integrated.md) | 엣지·백엔드·화면을 합친 최종 원고 |
| [백엔드 원고](specs/sw-registration-backend.md) | 서버 기능·구조 설명 |
| [엣지·AI 원고](specs/sw-registration-edge.md) | 엣지 탐지·캘리브레이션 도구 설명 |

## 8. 회의록

교수님·멘토 회의(`YYMMDD-meeting-notes.md`)와 팀 내부 회의(`YYMMDD-teammate-meeting-notes.md`). 파일은 [`meeting-notes/`](meeting-notes/)에 있습니다.

| 날짜 | 문서 | 내용 |
| --- | --- | --- |
| 09/11 | [회의록](meeting-notes/260911-meeting-notes.md) | 발표·제출 일정 공유, 회의 방식 정하기 |
| 09/14 | [팀 회의](meeting-notes/260914-teammate-meeting-notes.md) | 목표 설정, 모델·학습 방법 토의 |
| 09/18 | [회의록](meeting-notes/260918-meeting-notes.md) | 계획 발표, 데이터셋·인프라 구성 |
| 09/28 | [팀 회의](meeting-notes/260928-teammate-meeting-notes.md) | 주제 변경 시 고려할 점, ArUco 왜곡 보정 |
| 09/30 | [회의록](meeting-notes/260930-meeting-notes.md) | 실험 환경 구축, 멘토 피드백 |
| 10/07 | [회의록](meeting-notes/261007-meeting-notes.md) | 위치 오차 18cm → 7.7cm, 자동 배포·측정 |
| 10/14 | [회의록](meeting-notes/261014-meeting-notes.md) | 촬영 당일 진행 보고 |
| 11/04 | [회의록](meeting-notes/261104-meeting-notes.md) | 논문 투고, 1주 차 진행 보고 |
| 11/25 | [회의록](meeting-notes/261125-meeting-notes.md) | DIY실 실시간 연동 실험, 12/9까지 일정 |

## 폴더 구조

```text
docs/
├── README.md          이 문서
├── *.md               촬영·실험, 개선 기록, 1주 차 현황
├── specs/             설계·명세, 진행 기록, SW 등록 원고
│   └── examples/      예시 JSON과 스키마
├── benchmarks/        날짜별 측정 기록 (.md 요약 + .json 원본)
├── test-results/      시연 전 통합 점검 결과
├── meeting-notes/     회의록
└── assets/            README와 문서에 쓰는 그림
```

## 이름 규칙

- 측정·점검 기록: `YYYY-MM-DD-내용.md` (예: `2026-11-12-local-dashboard-validation.md`)
- 회의록: `YYMMDD-meeting-notes.md`
- 특정 날짜의 촬영·검증 문서: 이름 끝에 `MMDD` (예: `shoot-results-1125.md`)
