// 실행: npm test (node --test, 별도 설치 없음)
// 위험 팝업·경고음 규칙. 12/1~12/2에 고친 동작이 다시 깨지지 않게 확인한다
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Alert } from '../src/api/types.ts'
import { isRinging, muteAll, pendingDangers, pruneMuted, unmuteAll } from '../src/lib/dangerAlarm.ts'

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

const ids = (alerts: Alert[]) => alerts.map((a) => a.alertId)

test('팝업 대상: 지금 위험이고 확인 전인 경고만, 오래된 순서', () => {
  const alerts = [
    alert('late', { startedAtMs: 20 }),
    alert('early', { startedAtMs: 10 }),
    alert('warning', { level: 'warning' }), // 주의로 내려감
    alert('ended', { active: false }), // 상황 끝남
    alert('acked', { acknowledged: true }), // 이미 확인
  ]
  assert.deepEqual(ids(pendingDangers(alerts)), ['early', 'late'])
})

test('위험이 주의로 내려가면 팝업과 경고음이 바로 꺼짐', () => {
  const pending = pendingDangers([alert('a', { level: 'warning' })])
  assert.equal(pending.length, 0)
  assert.equal(isRinging(pending, new Set()), false)
})

test('소리 끄기는 지금 떠 있는 경고만, 새 위험이 생기면 다시 울림', () => {
  const muted = muteAll(new Set(), pendingDangers([alert('a'), alert('b')]))
  assert.equal(isRinging(pendingDangers([alert('a'), alert('b')]), muted), false)
  assert.equal(isRinging(pendingDangers([alert('a'), alert('b'), alert('c')]), muted), true)
})

test('소리 끈 경고 하나를 확인해도 남은 경고는 계속 조용함', () => {
  let muted = muteAll(new Set(), pendingDangers([alert('a'), alert('b')]))
  const pending = pendingDangers([alert('a', { acknowledged: true }), alert('b')])
  muted = pruneMuted(muted, pending)
  assert.deepEqual([...muted], ['b'])
  assert.equal(isRinging(pending, muted), false)
})

test('주의로 내려갔다가 같은 ID가 다시 위험해지면 또 울림', () => {
  let muted = muteAll(new Set(), pendingDangers([alert('a')]))
  muted = pruneMuted(muted, pendingDangers([alert('a', { level: 'warning' })]))
  assert.equal(muted.size, 0)
  assert.equal(isRinging(pendingDangers([alert('a')]), muted), true)
})

test('뺄 것이 없으면 같은 Set을 돌려줌 (다시 그리기 반복 방지)', () => {
  const pending = pendingDangers([alert('a')])
  const muted = muteAll(new Set(), pending)
  assert.equal(pruneMuted(muted, pending), muted)
})

test('다시 켜기는 지금 떠 있는 경고의 소리만 켬', () => {
  const pending = pendingDangers([alert('a')])
  const muted = unmuteAll(new Set(['a', 'other']), pending)
  assert.deepEqual([...muted], ['other'])
  assert.equal(isRinging(pending, muted), true)
})
