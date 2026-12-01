import { useState } from 'react'
import type { Camera } from '../api/types'

// 카메라 한 대의 실시간 영상 칸. 영상은 MJPEG 주소를 <img>로 띄운다.
// 주소(camera.streamUrl)가 없으면 빈 칸으로 둔다
// alert: 이 카메라에 보이는 객체가 경고에 걸려 있으면 칸을 강조하고 영상 속 번호를 보여준다
export default function CameraFeed({ camera, alert }: { camera: Camera; alert?: { level: 'warning' | 'danger'; labels: string[] } }) {
  const src = camera.streamUrl
  // 실패한 주소를 기억해서, 주소가 바뀌면 다시 시도한다
  const [failedSrc, setFailedSrc] = useState<string>()
  const failed = src !== undefined && failedSrc === src
  const name = camera.cameraId.toUpperCase()
  const state = camera.online === true ? 'ok' : camera.online === false ? 'offline' : 'unknown'
  const stateText = camera.online === true ? '연결' : camera.online === false ? '끊김' : '상태 미확인'

  return (
    <section className={`card camera-feed${alert ? ` camera-feed--${alert.level}` : ''}`} aria-label={`${name} 영상`}>
      <div className="card__head">
        <h2 className="grow">{name}</h2>
        <span className="small"><span className={`status-dot status-dot--${state}`} aria-hidden="true" /> {stateText}</span>
      </div>
      {alert && <p className="camera-feed__alert">{alert.level === 'danger' ? '위험' : '주의'} · {alert.labels.join(' · ')}</p>}
      <div className="camera-feed__frame">
        {src && !failed
          ? <img src={src} alt={`${name} 실시간 영상`} onError={() => setFailedSrc(src)} />
          : <span className="muted small">{src ? '영상을 불러오지 못했습니다' : '영상 준비 중'}</span>}
      </div>
    </section>
  )
}
