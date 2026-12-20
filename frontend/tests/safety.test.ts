// 실행: npm test (node --test, 별도 설치 없음)
// 평면도·경고 카드에 바로 보이는 판단(경고 단계, 위치 근거, 구역 경계점, 경과 시간)을 확인한다
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Alert, PpeState, TrackedObject, Vec2 } from '../src/api/types.ts'
import { alertBasis, formatSince, levelByObject, nearestPointOnPolygon, ppeStatus } from '../src/lib/safety.ts'

const alert = (alertId: string, over: Partial<Alert> = {}): Alert => ({
  alertId,
  areaId: 'A1',
  kind: 'collision',
  level: 'danger',
  startedAtMs: 0,
  reachedDanger: true,
  active: true,
  acknowledged: false,
  ...over,
})

const ppe: PpeState = { status: 'wearing', confidence: 0.9, observedAtMs: 0 }

const obj = (objectId: number, positionSource: TrackedObject['positionSource']): TrackedObject => ({
  objectId,
  cls: 'person',
  world: { x: 0, y: 0 },
  velocity: null,
  cameraTracks: {},
  positionSource,
  vest: ppe,
  helmet: ppe,
  zoneStates: [],
  trail: [],
})

test('객체 경고 단계: 주의와 위험이 함께 걸리면 위험이 남는다', () => {
  const levels = levelByObject([
    alert('a', { level: 'danger', object1Id: 1 }),
    alert('b', { level: 'warning', object1Id: 1 }),
  ])
  assert.equal(levels.get(1), 'danger')
})

test('객체 경고 단계: 충돌 경고는 두 객체 모두에 반영되고, 경고 없는 객체는 비어 있다', () => {
  const levels = levelByObject([alert('a', { level: 'warning', object1Id: 1, object2Id: 2 })])
  assert.equal(levels.get(1), 'warning')
  assert.equal(levels.get(2), 'warning')
  assert.equal(levels.has(3), false)
})

test('위치 근거: 가려진 물체가 섞이면 카메라 한 대 추정보다 먼저 알린다', () => {
  const a = alert('a', { object1Id: 1, object2Id: 2 })
  assert.equal(alertBasis(a, [obj(1, 'single_camera'), obj(2, 'held')]), '가려진 물체의 마지막 위치 기반')
  assert.equal(alertBasis(a, [obj(1, 'single_camera'), obj(2, 'two_camera')]), '카메라 한 대 추정 위치 기반')
})

test('위치 근거: 두 카메라로 확인된 위치면 문구가 없다', () => {
  const a = alert('a', { object1Id: 1, object2Id: 2 })
  assert.equal(alertBasis(a, [obj(1, 'two_camera'), obj(2, 'two_camera'), obj(3, 'held')]), null)
})

const square: Vec2[] = [{ x: 0, y: 0 }, { x: 2, y: 0 }, { x: 2, y: 2 }, { x: 0, y: 2 }]

test('구역 경계점: 변 바깥에서는 수선의 발, 모서리 바깥에서는 꼭짓점', () => {
  assert.deepEqual(nearestPointOnPolygon({ x: 1, y: -3 }, square), { x: 1, y: 0 })
  assert.deepEqual(nearestPointOnPolygon({ x: 5, y: 5 }, square), { x: 2, y: 2 })
})

test('구역 경계점: 구역 안에 있으면 가장 가까운 변으로 잇는다', () => {
  assert.deepEqual(nearestPointOnPolygon({ x: 1.8, y: 1 }, square), { x: 2, y: 1 })
})

test('구역 경계점: 꼭짓점이 겹쳐 길이 0인 변이 있어도 정상 값을 낸다', () => {
  const dup: Vec2[] = [{ x: 0, y: 0 }, { x: 0, y: 0 }, { x: 2, y: 0 }, { x: 2, y: 2 }, { x: 0, y: 2 }]
  const p = nearestPointOnPolygon({ x: 1, y: -3 }, dup)
  assert.deepEqual(p, { x: 1, y: 0 })
})

test('경과 시간: 음수는 0초, 60초부터는 분 단위', () => {
  assert.equal(formatSince(-500), '0.0초째')
  assert.equal(formatSince(12_340), '12.3초째')
  assert.equal(formatSince(59_900), '59.9초째')
  assert.equal(formatSince(60_000), '1분째')
  assert.equal(formatSince(185_000), '3분째')
})

test('보호구 상태: snapshot이 오래되면 마지막 값 대신 미판단', () => {
  assert.equal(ppeStatus({ ...ppe, status: 'not_wearing' }, false), 'not_wearing')
  assert.equal(ppeStatus({ ...ppe, status: 'not_wearing' }, true), 'unknown')
})
