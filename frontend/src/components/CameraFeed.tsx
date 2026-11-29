import { useState } from 'react'
import type { Camera } from '../api/types'

// 카메라 한 대의 실시간 영상 칸. 영상은 MJPEG 주소를 <img>로 띄운다.
// 주소 형식이 정해지기 전에는 src 없이 빈 칸으로 둔다
export default function CameraFeed({ camera, src }: { camera: Camera; src?: string }) {
  const [failed, setFailed] = useState(false)
  const name = camera.cameraId.toUpperCase()
  const state = camera.online === true ? 'ok' : camera.online === false ? 'offline' : 'unknown'
  const stateText = camera.online === true ? '연결' : camera.online === false ? '끊김' : '상태 미확인'

  return (
    <section className="card camera-feed" aria-label={`${name} 영상`}>
      <div className="card__head">
        <h2 className="grow">{name}</h2>
        <span className="small"><span className={`status-dot status-dot--${state}`} aria-hidden="true" /> {stateText}</span>
      </div>
      <div className="camera-feed__frame">
        {src && !failed
          ? <img src={src} alt={`${name} 실시간 영상`} onError={() => setFailed(true)} />
          : <span className="muted small">{src ? '영상을 불러오지 못했습니다' : '영상 준비 중'}</span>}
      </div>
    </section>
  )
}
