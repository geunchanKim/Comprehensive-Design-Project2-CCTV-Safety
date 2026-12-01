// 카메라 사진 좌표(px)와 바닥 좌표(m)를 서로 바꾼다.
// 데이터는 서버 GET /dashboard/floor-mapping (세션 카메라 보정값으로 만든 카메라별 3×3 변환 행렬).
// node 테스트에서도 그대로 불러오므로 이 파일은 런타임 import와 import.meta.env를 쓰지 않는다.

export type Point = [number, number]
export type Matrix = number[][]

export interface CameraMapping {
  image: string
  image_to_floor: Matrix
  floor_to_image: Matrix
}

export interface FloorMapping {
  coordinate_frame_id: string
  image_size: [number, number]
  map_bounds: { x_min: number; x_max: number; y_min: number; y_max: number }
  cameras: Record<string, CameraMapping>
  calibration?: string
  // 렌즈 왜곡을 반영하지 않은 pinhole 근사면 false. 사진 가장자리일수록 오차가 커진다
  distortion_corrected?: boolean
  // 아래 둘은 수작업 검증 자료(테스트용). 서버는 check_points를 빈 배열로 준다
  check_points?: { camera_id: string; pixel: Point; floor: Point }[]
  example_zones_px?: Record<string, Record<string, Point[]>>
}

// 행렬로 점을 옮긴다. 카메라 뒤쪽(w <= 0)이면 null
export function convert(m: Matrix, [a, b]: Point): Point | null {
  const [x, y, w] = m.map((r) => r[0] * a + r[1] * b + r[2])
  return w > 0 ? [x / w, y / w] : null
}

// 서버가 같은 점 두 번을 거부하므로 mm 단위로 맞춰 저장한다
export const roundMm = ([x, y]: Point): Point => [Math.round(x * 1000) / 1000, Math.round(y * 1000) / 1000]

export type PickResult = { ok: true; floor: Point } | { ok: false; reason: string }

// 사진에서 클릭한 점을 바닥 좌표로 바꾼다. 바닥으로 볼 수 없으면 이유를 돌려준다
export function pickFloor(mapping: FloorMapping, cameraId: string, pixel: Point, existing: Point[]): PickResult {
  const [w, h] = mapping.image_size
  if (pixel[0] < 0 || pixel[0] > w || pixel[1] < 0 || pixel[1] > h) return { ok: false, reason: '사진 안을 클릭해 주세요' }
  const raw = convert(mapping.cameras[cameraId].image_to_floor, pixel)
  const b = mapping.map_bounds
  if (!raw || raw[0] < b.x_min || raw[0] > b.x_max || raw[1] < b.y_min || raw[1] > b.y_max) {
    return { ok: false, reason: '바닥을 선택해 주세요' }
  }
  const floor = roundMm(raw)
  if (existing.some((p) => Math.hypot(p[0] - floor[0], p[1] - floor[1]) < 0.01)) {
    return { ok: false, reason: '이미 찍은 점과 너무 가깝습니다' }
  }
  return { ok: true, floor }
}

// 바닥 좌표 도형을 이 카메라 사진 좌표로. 한 점이라도 카메라 뒤면 그릴 수 없으므로 null
export function toImage(mapping: FloorMapping, cameraId: string, points: Point[]): Point[] | null {
  const out: Point[] = []
  for (const p of points) {
    const q = convert(mapping.cameras[cameraId].floor_to_image, p)
    if (!q) return null
    out.push(q)
  }
  return out
}

// ── 서버(RiskZone)와 같은 도형 검사. 저장 전에 미리 걸러 422를 줄인다 ──

const EPS = 1e-9
const cross = (a: Point, b: Point, c: Point) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

function onSegment(a: Point, b: Point, p: Point) {
  return Math.abs(cross(a, b, p)) <= EPS
    && Math.min(a[0], b[0]) <= p[0] && p[0] <= Math.max(a[0], b[0])
    && Math.min(a[1], b[1]) <= p[1] && p[1] <= Math.max(a[1], b[1])
}

function intersects(a: Point, b: Point, c: Point, d: Point) {
  return (cross(a, b, c) * cross(a, b, d) < 0 && cross(c, d, a) * cross(c, d, b) < 0)
    || onSegment(a, b, c) || onSegment(a, b, d) || onSegment(c, d, a) || onSegment(c, d, b)
}

// 문제가 없으면 null, 있으면 화면에 보여줄 이유
export function polygonProblem(points: Point[]): string | null {
  const n = points.length
  if (n < 3) return '점을 3개 이상 찍어 주세요'
  if (n > 64) return '점은 64개까지 찍을 수 있습니다'
  if (new Set(points.map((p) => p.join(','))).size !== n) return '같은 점이 두 번 들어 있습니다'
  let area = 0
  for (let i = 0; i < n; i++) {
    const a = points[i]
    const b = points[(i + 1) % n]
    area += a[0] * b[1] - a[1] * b[0]
  }
  if (Math.abs(area) < EPS) return '구역의 넓이가 0입니다'
  for (let i = 0; i < n; i++) {
    const a = points[i]
    const b = points[(i + 1) % n]
    if (Math.abs(cross(a, b, points[(i + 2) % n])) <= EPS) return '이웃한 세 점이 한 줄에 있습니다'
    for (let j = i + 1; j < n; j++) {
      if (j === i + 1 || (i === 0 && j === n - 1)) continue
      if (intersects(a, b, points[j], points[(j + 1) % n])) return '선이 서로 겹칩니다. 둘레를 따라 순서대로 찍어 주세요'
    }
  }
  return null
}
