// 실행: npm test (node --test, 별도 설치 없음)
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { convert, pickFloor, polygonProblem, toImage, type FloorMapping, type Point } from '../src/lib/floorMapping.ts'

// 11/25 basic 보정으로 만든 수작업 검증 자료 (check_points·example_zones_px 포함)
const mapping: FloorMapping = JSON.parse(readFileSync(new URL('./fixtures/floor-mapping-1125.json', import.meta.url), 'utf8'))

test('check_points: 사진 좌표 → 바닥 좌표 오차 0.001m 이내', () => {
  for (const c of mapping.check_points ?? []) {
    const floor = convert(mapping.cameras[c.camera_id].image_to_floor, c.pixel)
    assert.ok(floor, `${c.camera_id} ${c.pixel}`)
    assert.ok(Math.hypot(floor[0] - c.floor[0], floor[1] - c.floor[1]) < 0.001, `${c.camera_id} ${c.pixel} → ${floor}`)
  }
})

test('예시 구역: cam1 사진 → 바닥 → cam2 사진이 2px 이내로 맞음', () => {
  for (const [name, zone] of Object.entries(mapping.example_zones_px ?? {})) {
    const floor = zone.cam1.map((p) => convert(mapping.cameras.cam1.image_to_floor, p) as Point)
    const cam2 = toImage(mapping, 'cam2', floor)
    assert.ok(cam2, name)
    cam2.forEach((p, i) => assert.ok(Math.hypot(p[0] - zone.cam2[i][0], p[1] - zone.cam2[i][1]) < 2, `${name} ${i}`))
    assert.equal(polygonProblem(floor), null, name)
  }
})

test('클릭 거르기: 사진 밖, 지도 밖, 이미 찍은 점', () => {
  assert.equal(pickFloor(mapping, 'cam1', [-5, 500], []).ok, false)
  assert.equal(pickFloor(mapping, 'cam1', [960, 0], []).ok, false) // 천장 쪽: 지도 밖
  const first = pickFloor(mapping, 'cam1', [960, 700], [])
  assert.ok(first.ok)
  assert.equal(pickFloor(mapping, 'cam1', [961, 700], [first.floor]).ok, false)
})

test('도형 검사: 서버와 같은 규칙', () => {
  assert.equal(polygonProblem([[0, 0], [1, 0], [1, 1], [0, 1]]), null)
  assert.notEqual(polygonProblem([[0, 0], [1, 0]]), null)
  assert.notEqual(polygonProblem([[0, 0], [1, 1], [1, 0], [0, 1]]), null) // 꼬인 사각형
  assert.notEqual(polygonProblem([[0, 0], [1, 0], [2, 0], [1, 1]]), null) // 한 줄에 세 점
})
