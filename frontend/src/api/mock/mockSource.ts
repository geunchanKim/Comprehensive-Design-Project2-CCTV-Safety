import type { DataSource } from '../source'
import type { Alert, AreaConfig } from '../types'
import { withStreamUrl } from '../../lib/cameraStreams'
import { ALERTS, AREA_CONFIGS, AREAS, CAMERAS, CLASSES, OBJECTS } from './data'

// 불러온 시각 기준으로 경고 시작 시각을 고정해 두면 지속 시간이 실제처럼 늘어난다
const loadedAt = Date.now()
const alerts: Alert[] = ALERTS.map(({ sinceMs, ...rest }) => ({ ...rest, startedAtMs: loadedAt - sinceMs }))

const delay = <T,>(value: T, signal?: AbortSignal) =>
  new Promise<T>((resolve, reject) => {
    const onAbort = () => {
      clearTimeout(timer)
      reject(new DOMException('aborted', 'AbortError'))
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', onAbort)
      resolve(structuredClone(value))
    }, 120)
    signal?.addEventListener('abort', onAbort, { once: true })
  })

// 예시 데이터가 없는 구역은 크기만 맞춘 빈 평면도로 보여준다
const configOf = (areaId: string): AreaConfig => {
  const known = AREA_CONFIGS[areaId]
  if (known) return known
  const summary = AREAS.find((a) => a.areaId === areaId)
  if (!summary) throw new Error(`unknown area ${areaId}`)
  return {
    areaId, name: summary.name, coordinateFrameId: `site-${areaId.toLowerCase()}`,
    bounds: { xMin: 0, xMax: summary.rect.w, yMin: 0, yMax: summary.rect.h }, background: { kind: 'blocks' }, zones: [],
  }
}

export const mockSource: DataSource = {
  listAreas: (signal) => delay(AREAS, signal),

  getAreaSnapshot: (areaId, signal) =>
    delay(
      {
        config: configOf(areaId),
        classes: CLASSES,
        objects: OBJECTS[areaId] ?? [],
        alerts: alerts.filter((a) => a.areaId === areaId),
        // 보호구 판정은 예시 구역 A만 켜져 있다고 가정 (나머지는 미판단 표시 확인용)
        // A에는 착용·미착용·미판단(사람 #5 안전모)이 섞여 있다
        evaluated: { collision: true, zone: true, vest: areaId === 'A', helmet: areaId === 'A' },
        capturedAtMs: Date.now(),
        staleAfterMs: 1000,
      },
      signal,
    ),

  listCameras: (areaId, signal) =>
    delay((CAMERAS[areaId] ?? []).map((c) => withStreamUrl({ ...c, lastFrameAtMs: c.online ? Date.now() - 30 : null })), signal),

  listActiveAlerts: (signal) => delay(alerts, signal),

  acknowledgeAlert: async (alertId) => {
    const alert = alerts.find((a) => a.alertId === alertId)
    if (alert) alert.acknowledged = true
  },
}
