import { getJson, postJson } from './client'
import type { DataSource } from './source'
import { withStreamUrl } from '../lib/cameraStreams'
import type { Alert, AreaConfig, AreaSnapshot, AreaSummary, Camera, ClassInfo, PositionSource, PpeState, TrackedObject, Vec2 } from './types'

// 서버에 구역 목록 API가 생기기 전까지는 구역 하나로 운영한다.
// 구역이 늘면 이 목록을 서버 응답(GET /dashboard/areas 등)으로 바꾸면 된다.
// 서버 응답에 area_id가 없을 때는 첫 구역으로 본다.
const AREAS: Pick<AreaSummary, 'areaId' | 'name' | 'rect'>[] = [
  { areaId: 'A', name: '구역 A', rect: { x: 0, y: 0, w: 0, h: 0 } },
]
const DEFAULT_AREA_ID = AREAS[0].areaId

interface ApiCamera {
  camera_id?: string
  cameraId?: string
  // 서버(GET /dashboard/cameras)는 world {x,y,z}와 horizontal_fov_deg를 준다
  world?: Vec2 & { z?: number }
  position?: Vec2
  yaw_deg?: number
  yawDeg?: number
  horizontal_fov_deg?: number | null
  fov_deg?: number
  fovDeg?: number
  // null은 heartbeat 미수신(상태 미확인). false(끊김)와 구분한다
  online: boolean | null
  last_frame?: { server_observed_at_ms: number } | null
  last_frame_at_ms?: number | null
  lastFrameAtMs?: number | null
  // 실시간 영상(MJPEG) 주소. 서버가 아직 주지 않으면 VITE_CAMERA_STREAMS로 대신한다
  stream_url?: string | null
}

interface ApiSnapshot {
  area_id?: string
  areaId?: string
  area_name?: string
  areaName?: string
  map: {
    coordinate_frame_id?: string
    coordinateFrameId?: string
    bounds: { x_min?: number; x_max?: number; y_min?: number; y_max?: number; xMin?: number; xMax?: number; yMin?: number; yMax?: number }
  }

  stale_after_ms?: number
  staleAfterMs?: number
  supported_classes?: string[]
  supportedClasses?: string[]
  objects: ApiObject[]
  zones?: ApiZone[]
  collision_evaluated?: boolean
  zone_evaluated?: boolean
  vest_evaluated?: boolean
  helmet_evaluated?: boolean
  evaluated?: { collision: boolean; zone: boolean; vest: boolean; helmet?: boolean }
  captured_at_ms?: number
  capturedAtMs?: number
}

interface ApiCamerasResponse {
  cameras: ApiCamera[]
}

interface ApiObject {
  object_id?: number
  objectId?: number
  cls: string
  world: Vec2
  velocity: Vec2 | null
  camera_tracks?: Record<string, number>
  cameraTracks?: Record<string, number>
  position_source?: PositionSource
  positionSource?: PositionSource
  // 사람별 보호구 상태. 이전 서버는 helmet이 없으므로 없으면 unknown으로 본다
  vest?: ApiPpeState | null
  helmet?: ApiPpeState | null
  zone_states?: ApiZoneState[]
  zoneStates?: ApiZoneState[]
}

interface ApiPpeState {
  status: PpeState['status']
  confidence: number | null
  observed_at_ms?: number | null
  observedAtMs?: number | null
}

const mapPpe = (state: ApiPpeState | null | undefined): PpeState => ({
  status: state?.status ?? 'unknown',
  confidence: state?.confidence ?? null,
  observedAtMs: value(state?.observed_at_ms, state?.observedAtMs, null),
})

interface ApiZoneState {
  zone_id?: string
  zoneId?: string
  status: TrackedObject['zoneStates'][number]['status']
  distance_m?: number | null
  distanceM?: number | null
}

interface ApiZone {
  zone_id?: string
  zoneId?: string
  name: string
  vertices: Vec2[] | [number, number][]
  warning_distance_m?: number
  warningDistanceM?: number
  enabled: boolean
}

const value = <T>(snake: T | undefined, camel: T | undefined, fallback: T): T => snake ?? camel ?? fallback

// 운영 조건(session_id·calibration_profile·algorithm) 쿼리. 구역 설정 화면도 같은 조건을 쓴다
export const queryFor = (areaId?: string) => {
  const query = new URLSearchParams()
  if (areaId) query.set('area_id', areaId)
  const conditions = [
    ['session_id', import.meta.env.VITE_SESSION_ID],
    ['calibration_profile', import.meta.env.VITE_CALIBRATION_PROFILE],
    ['algorithm', import.meta.env.VITE_ALGORITHM],
  ] as const
  const configuredCount = conditions.filter(([, condition]) => Boolean(condition)).length
  if (configuredCount !== 0 && configuredCount !== conditions.length) {
    throw new Error('VITE_SESSION_ID, VITE_CALIBRATION_PROFILE, and VITE_ALGORITHM must be set together')
  }
  for (const [key, condition] of conditions) {
    if (condition) query.set(key, condition)
  }
  return query.toString()
}

const pathWithQuery = (path: string, areaId?: string) => {
  const query = queryFor(areaId)
  return query ? `${path}?${query}` : path
}

const mapBounds = (bounds: ApiSnapshot['map']['bounds']) => ({
  xMin: value(bounds.x_min, bounds.xMin, 0),
  xMax: value(bounds.x_max, bounds.xMax, 0),
  yMin: value(bounds.y_min, bounds.yMin, 0),
  yMax: value(bounds.y_max, bounds.yMax, 0),
})

const mapCamera = (camera: ApiCamera): Camera => ({
  cameraId: value(camera.camera_id, camera.cameraId, ''),
  position: camera.position ?? (camera.world ? { x: camera.world.x, y: camera.world.y } : { x: 0, y: 0 }),
  yawDeg: value(camera.yaw_deg, camera.yawDeg, 0),
  fovDeg: camera.horizontal_fov_deg ?? value(camera.fov_deg, camera.fovDeg, 0),
  online: camera.online ?? null,
  lastFrameAtMs: camera.last_frame?.server_observed_at_ms ?? value(camera.last_frame_at_ms, camera.lastFrameAtMs, null),
  ...(camera.stream_url ? { streamUrl: camera.stream_url } : {}),
})

const mapZone = (zone: ApiZone) => ({
  zoneId: value(zone.zone_id, zone.zoneId, ''),
  name: zone.name,
  vertices: zone.vertices.map((vertex) => Array.isArray(vertex) ? { x: vertex[0], y: vertex[1] } : vertex),
  warningDistanceM: value(zone.warning_distance_m, zone.warningDistanceM, 0),
  enabled: zone.enabled,
})

const mapObject = (object: ApiObject): TrackedObject => {
  const cameraTracks = value(object.camera_tracks, object.cameraTracks, {})
  return {
    objectId: value(object.object_id, object.objectId, 0),
    cls: object.cls,
    world: object.world,
    velocity: object.velocity,
    cameraTracks,
    // 예전 서버는 position_source를 보내지 않으므로 track 수로 판단한다
    positionSource: value(object.position_source, object.positionSource,
      Object.keys(cameraTracks).length < 2 ? 'single_camera' : 'two_camera'),
    vest: mapPpe(object.vest),
    helmet: mapPpe(object.helmet),
    zoneStates: (value(object.zone_states, object.zoneStates, []) as ApiZoneState[]).map((state) => ({
      zoneId: value(state.zone_id, state.zoneId, ''),
      status: state.status,
      distanceM: value(state.distance_m, state.distanceM, null),
    })),
    trail: [],
  }
}

interface ApiAlert {
  alert_id?: string
  alertId?: string
  area_id?: string
  areaId?: string
  kind: Alert['kind']
  level: Alert['level']
  // 서버(GET /alerts)는 정렬된 객체 ID 배열을 준다. 충돌은 2개, 구역은 1개
  object_ids?: number[]
  object1_id?: number
  object1Id?: number
  object2_id?: number
  object2Id?: number
  zone_id?: string
  zoneId?: string
  distance_m?: number
  distanceM?: number
  ttc_s?: number
  ttcS?: number
  contact?: Vec2
  message?: string
  started_at_ms?: number
  startedAtMs?: number
  // 서버는 위험까지 간 적이 있으면 reached_danger를 true로 유지한다
  reached_danger?: boolean
  reachedDanger?: boolean
  active?: boolean
  ended_at_ms?: number | null
  acknowledged: boolean
  action?: string | null
}

const mapAlert = (alert: ApiAlert): Alert => ({
  alertId: value(alert.alert_id, alert.alertId, ''),
  areaId: value(alert.area_id, alert.areaId, DEFAULT_AREA_ID),
  kind: alert.kind,
  level: alert.level,
  object1Id: alert.object_ids?.[0] ?? value(alert.object1_id, alert.object1Id, undefined),
  object2Id: alert.object_ids?.[1] ?? value(alert.object2_id, alert.object2Id, undefined),
  zoneId: value(alert.zone_id, alert.zoneId, undefined),
  distanceM: value(alert.distance_m, alert.distanceM, undefined),
  ttcS: value(alert.ttc_s, alert.ttcS, undefined),
  contact: alert.contact,
  message: alert.message,
  startedAtMs: value(alert.started_at_ms, alert.startedAtMs, 0),
  // 이전 서버는 두 값이 없다. 그때는 지금 단계와 진행 중으로 본다
  reachedDanger: value(alert.reached_danger, alert.reachedDanger, alert.level === 'danger'),
  active: alert.active ?? true,
  ...(alert.ended_at_ms != null ? { endedAtMs: alert.ended_at_ms } : {}),
  acknowledged: alert.acknowledged,
})

const classInfo = (cls: string): ClassInfo => ({
  cls,
  label: cls,
  shape: cls === 'person' ? 'circle' : cls === 'cart' ? 'wide' : 'square',
  protected: cls === 'person',
})

const mapSnapshot = (snapshot: ApiSnapshot, alerts: Alert[]): AreaSnapshot => {
  const areaId = value(snapshot.area_id, snapshot.areaId, DEFAULT_AREA_ID)
  const bounds = mapBounds(snapshot.map.bounds)
  const classes = value(snapshot.supported_classes, snapshot.supportedClasses, []).map(classInfo)
  const zones = (snapshot.zones ?? []).map(mapZone)

  const config: AreaConfig = {
    areaId,
    name: value(snapshot.area_name, snapshot.areaName, AREAS.find((area) => area.areaId === areaId)?.name ?? areaId),
    coordinateFrameId: value(snapshot.map.coordinate_frame_id, snapshot.map.coordinateFrameId, ''),
    bounds,
    background: { kind: 'blocks' },
    zones,
  }

  return {
    config,
    classes,
    objects: snapshot.objects.map(mapObject),
    alerts: alerts.filter((alert) => alert.areaId === areaId),
    evaluated: snapshot.evaluated
      ? { ...snapshot.evaluated, helmet: snapshot.evaluated.helmet ?? false }
      : {
          collision: snapshot.collision_evaluated ?? false,
          zone: snapshot.zone_evaluated ?? false,
          vest: snapshot.vest_evaluated ?? false,
          helmet: snapshot.helmet_evaluated ?? false,
        },
    capturedAtMs: value(snapshot.captured_at_ms, snapshot.capturedAtMs, 0),
    staleAfterMs: value(snapshot.stale_after_ms, snapshot.staleAfterMs, 1000),
  }
}

// 구역 상태: 미확인 위험 > 주의 > 카메라가 모두 연결돼 있으면 정상, 아니면 감시 불가
const areaStatus = (alerts: Alert[], cameras: Camera[]): AreaSummary['status'] => {
  if (alerts.some((alert) => alert.level === 'danger')) return 'danger'
  if (alerts.some((alert) => alert.level === 'warning')) return 'warning'
  return cameras.length > 0 && cameras.every((camera) => camera.online === true) ? 'ok' : 'offline'
}

const httpSource: DataSource = {
  async listAreas(signal) {
    const alerts = await httpSource.listActiveAlerts(signal)
    return Promise.all(AREAS.map(async (area) => {
      const [cameras, snapshot] = await Promise.all([
        httpSource.listCameras(area.areaId, signal),
        httpSource.getAreaSnapshot(area.areaId, signal).catch(() => null),
      ])
      const areaAlerts = alerts.filter((alert) => alert.areaId === area.areaId)
      return {
        ...area,
        status: areaStatus(areaAlerts, cameras),
        people: snapshot?.objects.filter((object) => object.cls === 'person').length ?? null,
        cameras: { online: cameras.filter((camera) => camera.online === true).length, total: cameras.length },
      }
    }))
  },

  async getAreaSnapshot(areaId, signal) {
    const [snapshot, alertsResponse] = await Promise.all([
      getJson<ApiSnapshot>(pathWithQuery('/dashboard/snapshot', areaId), signal),
      getJson<ApiAlert[] | { alerts: ApiAlert[] }>(pathWithQuery('/alerts'), signal),
    ])
    const alerts = (Array.isArray(alertsResponse) ? alertsResponse : alertsResponse.alerts).map(mapAlert)
    return mapSnapshot(snapshot, alerts)
  },

  async listCameras(areaId, signal) {
    const response = await getJson<ApiCamera[] | ApiCamerasResponse>(pathWithQuery('/dashboard/cameras', areaId), signal)
    return (Array.isArray(response) ? response : response.cameras).map(mapCamera).map(withStreamUrl)
  },

  async listActiveAlerts(signal) {
    const response = await getJson<ApiAlert[] | { alerts: ApiAlert[] }>(pathWithQuery('/alerts'), signal)
    return (Array.isArray(response) ? response : response.alerts).map(mapAlert)
  },

  // ack도 snapshot·cameras·alerts와 같은 세 조건을 붙여야 서버가 같은 경고를 찾는다 (없으면 404)
  acknowledgeAlert(alertId, action) {
    return postJson(pathWithQuery(`/alerts/${encodeURIComponent(alertId)}/ack`), { action })
  },
}

export default httpSource
