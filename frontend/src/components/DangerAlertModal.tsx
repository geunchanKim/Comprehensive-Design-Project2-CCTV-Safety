import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { dataSource } from '../api/source'
import type { Alert, AreaSnapshot, AreaSummary, Camera, TrackedObject } from '../api/types'
import { enableAudio, useAlarm } from '../lib/alarm'
import { alertBasis, alertTitle, formatClock, KIND_TEXT, objectName } from '../lib/safety'
import FloorPlan from './FloorPlan'

const ACTIONS: [string | null, string][] = [
  ['radio', '현장 무전 지시'],
  ['dispatch', '담당자 출동'],
  ['false-positive', '오탐'],
  [null, '확인만'],
]

interface Props {
  alerts: Alert[]
  areas: AreaSummary[]
  nowMs: number
  onAcknowledge: (alertId: string, action: string | null) => Promise<void>
}

// 위험(danger) 발생 시 모든 화면 위에 뜨고, 확인해야만 닫힌다. 주의는 여기 뜨지 않는다
export default function DangerAlertModal({ alerts, areas, nowMs, onAcknowledge }: Props) {
  const pending = alerts.filter((a) => a.level === 'danger' && !a.acknowledged).sort((a, b) => a.startedAtMs - b.startedAtMs)
  const alert = pending[0]
  if (!alert) return null
  // 경고가 바뀌면 key로 새로 마운트해서 이전 경고의 평면도·조치 선택이 남지 않게 한다
  return (
    <DangerAlert key={alert.alertId} alert={alert} moreCount={pending.length - 1}
      area={areas.find((a) => a.areaId === alert.areaId)} nowMs={nowMs} onAcknowledge={onAcknowledge} />
  )
}

interface AlertProps {
  alert: Alert
  moreCount: number
  area: AreaSummary | undefined
  nowMs: number
  onAcknowledge: Props['onAcknowledge']
}

function DangerAlert({ alert, moreCount, area, nowMs, onAcknowledge }: AlertProps) {
  const [snapshot, setSnapshot] = useState<AreaSnapshot | null>(null)
  const [cameras, setCameras] = useState<Camera[]>([])
  const [busy, setBusy] = useState(false)
  // 구역으로 이동하면 팝업을 오른쪽 아래로 접는다. 확인 전까지는 사라지지 않는다
  const [docked, setDocked] = useState(false)
  const confirmRef = useRef<HTMLButtonElement>(null)
  const [failedSrc, setFailedSrc] = useState<string>()
  // 확인 전까지 경고음을 반복한다. 접어 둔 상태에서도 울린다. 끄기는 이 경고에만 적용된다
  const [muted, setMuted] = useState(false)
  const alarm = useAlarm(true, muted)

  useEffect(() => {
    const ctrl = new AbortController()
    dataSource.getAreaSnapshot(alert.areaId, ctrl.signal).then(setSnapshot).catch(() => {})
    dataSource.listCameras(alert.areaId, ctrl.signal).then(setCameras).catch(() => {})
    confirmRef.current?.focus()
    return () => ctrl.abort()
  }, [alert.areaId])

  const title = snapshot ? alertTitle(alert, snapshot.objects, snapshot.config.zones, snapshot.classes) : KIND_TEXT[alert.kind]
  // 위험에 걸린 객체가 보이는 카메라의 실시간 영상을 보여준다. 영상이 없거나 실패하면 평면도로 대신한다
  const involved = snapshot
    ? snapshot.objects.filter((o) => o.objectId === alert.object1Id || o.objectId === alert.object2Id)
    : []
  const live = pickLiveCamera(cameras, involved)
  const showVideo = live?.streamUrl !== undefined && failedSrc !== live.streamUrl

  // 조치 버튼 하나로 조치 기록과 확인을 같이 한다
  const confirm = async (action: string | null) => {
    setBusy(true)
    try {
      await onAcknowledge(alert.alertId, action)
    } finally {
      setBusy(false)
    }
  }

  if (docked) {
    return (
      <aside className="danger-dock" role="alert" aria-label="확인 대기 중인 위험">
        <span className="level-tag level-tag--danger">위험</span>
        <span className="grow">
          <b>{title}</b>
          <span className="muted small"> · {area?.name ?? alert.areaId}{moreCount > 0 ? ` 외 ${moreCount}건` : ''}</span>
        </span>
        {alarm === 'blocked' && <button type="button" className="btn" onClick={() => void enableAudio()}>경고음 켜기</button>}
        <button type="button" className="btn" onClick={() => setDocked(false)}>자세히</button>
        <button type="button" className="btn btn--danger" onClick={() => confirm(null)} disabled={busy}>확인</button>
      </aside>
    )
  }

  return (
    <div className="modal-backdrop">
      <section className="danger-modal" role="alertdialog" aria-modal="true" aria-labelledby="danger-title">
        <header className="danger-modal__bar">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z" />
            <path d="M12 9v4M12 17h.01" />
          </svg>
          <strong>위험 발생</strong>
          <span>{area ? `${area.areaId} ${area.name}` : alert.areaId}</span>
          {moreCount > 0 && <span className="danger-modal__more">외 {moreCount}건</span>}
          <span className="mono danger-modal__time">{formatClock(alert.startedAtMs)}</span>
        </header>

        <div className="danger-modal__body">
          <div>
            <h2 id="danger-title">{title}</h2>
            <span className="muted">{KIND_TEXT[alert.kind]}</span>
            {snapshot && alertBasis(alert, snapshot.objects) && <span className="basis-tag">{alertBasis(alert, snapshot.objects)}</span>}
          </div>
          <dl className="stat-grid">
            <div><dt>거리</dt><dd className="mono danger-text">{alert.distanceM !== undefined ? `${alert.distanceM.toFixed(2)} m` : '—'}</dd></div>
            <div><dt>예상 접촉</dt><dd className="mono danger-text">{alert.ttcS !== undefined ? `${alert.ttcS.toFixed(1)} s` : '—'}</dd></div>
            <div><dt>지속</dt><dd className="mono">{((nowMs - alert.startedAtMs) / 1000).toFixed(1)} s</dd></div>
          </dl>

          <figure className="danger-modal__snapshot">
            {showVideo && live ? (
              <>
                <figcaption className="muted small">
                  실시간 영상 · {live.cameraId.toUpperCase()}
                  {involved.filter((o) => o.cameraTracks[live.cameraId] !== undefined).map((o) => (
                    <span key={o.objectId}> · {snapshot ? objectName(o, snapshot.classes) : `#${o.objectId}`} = 영상 #{o.cameraTracks[live.cameraId]}</span>
                  ))}
                </figcaption>
                <div className="camera-feed__frame">
                  <img src={live.streamUrl} alt={`${live.cameraId.toUpperCase()} 실시간 영상, ${title}`} onError={() => setFailedSrc(live.streamUrl)} />
                </div>
              </>
            ) : snapshot ? (
              <>
                <figcaption className="muted small">
                  발생 순간 평면도{area ? ` · ${area.name}` : ''}
                  {live && <> · 영상을 불러오지 못해 평면도로 표시</>}
                </figcaption>
              <FloorPlan compact label={`${area?.name ?? ''} 평면도, ${title}`} config={snapshot.config} cameras={cameras}
                classes={snapshot.classes} objects={snapshot.objects} alerts={[alert]}
                layers={{ trail: false, fov: false, zones: true }} />
              </>
            ) : (
              <div className="placeholder-box">평면도 불러오는 중…</div>
            )}
          </figure>

          <div className={`alarm-bar alarm-bar--${alarm}`} role="status">
            {alarm === 'playing' && <>
              <span className="grow">경고음 재생 중 · 확인하면 멈춥니다</span>
              <button type="button" className="btn" onClick={() => setMuted(true)}>이 경고 소리 끄기</button>
            </>}
            {alarm === 'blocked' && <>
              <span className="grow">브라우저가 경고음을 막았습니다</span>
              <button type="button" className="btn btn--danger" onClick={() => void enableAudio()}>경고음 켜기</button>
            </>}
            {alarm === 'muted' && <>
              <span className="grow">이 경고의 소리를 껐습니다</span>
              <button type="button" className="btn" onClick={() => setMuted(false)}>다시 켜기</button>
            </>}
          </div>

          {/* 위급할 때 한 번에 누를 수 있게 조치마다 큰 버튼. 누르면 그 조치로 확인된다.
              처음 초점은 "확인만"에 둬서 Enter를 잘못 눌러도 엉뚱한 조치가 기록되지 않게 한다 */}
          <div className="action-grid" role="group" aria-label="조치하고 확인">
            {ACTIONS.map(([value, text]) => (
              <button key={text} ref={value === null ? confirmRef : undefined} type="button"
                className={`btn btn--xl${value === 'radio' ? ' btn--danger' : ''}`} onClick={() => confirm(value)} disabled={busy}>
                {text}
              </button>
            ))}
          </div>
          <Link to={`/areas/${alert.areaId}`} className="btn" onClick={() => setDocked(true)}>확인하지 않고 구역으로 이동</Link>
          <p className="muted small center">확인 시각과 조치가 기록에 남습니다 ·위험이 끝나도 확인 전까지 닫히지 않습니다</p>
        </div>
      </section>
    </div>
  )
}

// 위험에 걸린 객체를 가장 많이 보는 카메라 중 영상 주소가 있고 끊기지 않은 것
function pickLiveCamera(cameras: Camera[], objects: TrackedObject[]) {
  const seen = (c: Camera) => objects.filter((o) => o.cameraTracks[c.cameraId] !== undefined).length
  return cameras
    .filter((c) => c.streamUrl !== undefined && c.online !== false && seen(c) > 0)
    .sort((a, b) => seen(b) - seen(a))[0]
}
