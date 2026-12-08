import { queryFor } from './httpSource'
import { detailOf } from './zones'
import type { FloorMapping } from '../lib/floorMapping'

// 구역 설정용 바닥 변환 (GET /dashboard/floor-mapping).
// 서버가 세션 카메라 보정값으로 계산하므로 재보정하면 다음 조회에 바로 반영된다.

const STATUS_TEXT: Record<number, string> = {
  404: '이 세션에 지도나 카메라 보정이 등록되지 않았습니다',
  409: '카메라 보정값으로 바닥 변환을 만들 수 없습니다. 보정값과 카메라 영상 크기를 확인해 주세요',
  422: '운영 조건(session_id·calibration_profile·algorithm)이 잘못됐습니다',
  503: '서버 기본 운영 조건이 없습니다. VITE_SESSION_ID·VITE_CALIBRATION_PROFILE·VITE_ALGORITHM을 설정해 주세요',
}

export async function getFloorMapping(signal?: AbortSignal): Promise<FloorMapping> {
  const query = queryFor()
  const res = await fetch(`/api/dashboard/floor-mapping${query ? `?${query}` : ''}`, { cache: 'no-store', signal })
  if (!res.ok) {
    const detail = await detailOf(res)
    const base = STATUS_TEXT[res.status] ?? `바닥 변환을 불러오지 못했습니다 (${res.status})`
    throw new Error(detail ? `${base} · ${detail}` : base)
  }
  return (await res.json()) as FloorMapping
}
