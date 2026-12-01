import { queryFor } from './httpSource'
import type { Point } from '../lib/floorMapping'

// 위험구역 조회·저장 (GET/PUT /dashboard/zones).
// PUT은 구역 전체를 바꾸므로 받은 목록에 새 구역을 붙여 보내고, If-Match에 받은 버전(ETag)을 넣는다.

export interface RiskZone {
  zone_id: string
  name: string
  vertices: Point[]
  warning_distance_m: number
  enabled: boolean
}

export interface ZoneSet {
  schema_version: '1.0'
  coordinate_system: 'world_xy_m'
  coordinate_frame_id: string
  zones: RiskZone[]
}

export interface ZonesWithVersion {
  zoneSet: ZoneSet
  etag: string
}

const STATUS_TEXT: Record<number, string> = {
  404: '이 세션에 지도가 등록되지 않았습니다. 세션 설정을 확인해 주세요',
  412: '다른 사람이 먼저 구역을 바꿨습니다. 최신 구역을 불러왔으니 다시 저장해 주세요',
  422: '구역 모양이나 값이 잘못됐습니다. 선이 겹치지 않게 다시 골라 주세요',
  428: '구역 버전(If-Match)이 빠졌습니다. 저장 코드를 확인해 주세요',
}

export class ZonesError extends Error {
  readonly status: number

  constructor(status: number, detail?: string) {
    const base = STATUS_TEXT[status] ?? `서버 오류 (${status})`
    super(detail ? `${base} · ${detail}` : base)
    this.status = status
  }
}

const zonesUrl = () => {
  const query = queryFor()
  return `/api/dashboard/zones${query ? `?${query}` : ''}`
}

// FastAPI 오류 응답의 detail을 사람이 읽을 수 있게 한 줄로
export async function detailOf(res: Response) {
  try {
    const body = await res.json()
    if (typeof body.detail === 'string') return body.detail
    if (Array.isArray(body.detail)) return body.detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join(', ')
  } catch {
    // 본문이 JSON이 아니면 상태 코드 문구만 쓴다
  }
  return undefined
}

export async function getZones(signal?: AbortSignal): Promise<ZonesWithVersion> {
  const res = await fetch(zonesUrl(), { cache: 'no-store', signal })
  if (!res.ok) throw new ZonesError(res.status, await detailOf(res))
  // 서버는 "3" 형식을 기대한다. HTTPS 프록시를 거치며 W/가 붙어도 동작하게 뗀다
  const etag = res.headers.get('ETag')?.replace(/^W\//, '')
  if (!etag) throw new ZonesError(0, '구역 버전(ETag)이 없습니다')
  return { zoneSet: (await res.json()) as ZoneSet, etag }
}

export async function putZones(zoneSet: ZoneSet, etag: string): Promise<void> {
  const res = await fetch(zonesUrl(), {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', 'If-Match': etag },
    body: JSON.stringify(zoneSet),
  })
  if (!res.ok) throw new ZonesError(res.status, await detailOf(res))
}
