import type { Camera } from '../api/types'

// 카메라별 실시간 영상(MJPEG) 주소. 서버(GET /dashboard/cameras)의 stream_url을 먼저 쓰고,
// 서버가 주지 않는 카메라만 이 프론트 설정으로 채운다.
// 형식: VITE_CAMERA_STREAMS=cam1=http://192.168.0.10:8081/cam1.mjpg,cam2=http://192.168.0.10:8081/cam2.mjpg
// 카메라 ID는 서버의 camera_id와 같아야 한다
const STREAMS = parseStreams(import.meta.env.VITE_CAMERA_STREAMS)

function parseStreams(raw: string | undefined) {
  const streams = new Map<string, string>()
  for (const entry of (raw ?? '').split(',')) {
    const at = entry.indexOf('=')
    const cameraId = entry.slice(0, at).trim()
    const url = entry.slice(at + 1).trim()
    if (at > 0 && cameraId && url) streams.set(cameraId, url)
  }
  return streams
}

export function withStreamUrl(camera: Camera): Camera {
  if (camera.streamUrl) return camera
  const streamUrl = STREAMS.get(camera.cameraId)
  return streamUrl ? { ...camera, streamUrl } : camera
}
