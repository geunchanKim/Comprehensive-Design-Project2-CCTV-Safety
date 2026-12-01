import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { dataSource } from '../api/source'
import type { Alert, AreaSnapshot, AreaSummary, Camera, TrackedObject } from '../api/types'
import { enableAudio, useAlarm, type AlarmState } from '../lib/alarm'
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

// 위험까지 간 경고는 주의로 내려가거나 끝나도 확인 전까지 팝업을 유지한다
const needsConfirm = (a: Alert) => (a.level === 'danger' || a.reachedDanger) && !a.acknowledged

// 지금 상황. 끝난 위험을 현재 상황으로 착각하지 않게 팝업에 함께 보여 준다
const STAGE = {
  danger: { text: '위험', tag: 'danger' },
  warning: { text: '주의', tag: 'warning' },
  ended: { text: '종료됨', tag: 'ended' },
} as const
const stageOf = (a: Alert) => STAGE[!a.active ? 'ended' : a.level]

// 위험 발생 시 모든 화면 위에 뜨고, 확인해야만 닫힌다. 위험까지 가지 않은 주의는 여기 뜨지 않는다.
// 경고음도 여기서 관리한다. 팝업은 가장 오래된 경고 하나만 보여 주지만, 소리는 미확인 위험 전체를 기준으로 한다
export default function DangerAlertModal({ alerts, areas, nowMs, onAcknowledge }: Props) {
  const pending = alerts.filter(needsConfirm).sort((a, b) => a.startedAtMs - b.startedAtMs)
  // 소리를 끈 경고 ID. 끈 뒤에 새 ID가 생기면 다시 울린다
  const [mutedIds, setMutedIds] = useState<ReadonlySet<string>>(new Set())
  const ringing = pending.some((a) => !mutedIds.has(a.alertId))
  const alarm = useAlarm(ringing)

  // 다른 화면에서 확인된 경고도 끈 목록에서 뺀다. 같은 ID가 다시 위험해지면 또 울려야 한다
  const acked = alerts.filter((a) => a.acknowledged && mutedIds.has(a.alertId)).map((a) => a.alertId)
  if (acked.length > 0) setMutedIds(without(mutedIds, acked))

  const acknowledge = async (alertId: string, action: string | null) => {
    await onAcknowledge(alertId, action)
    setMutedIds((prev) => without(prev, [alertId]))
  }
  const muteCurrent = () => setMutedIds((prev) => new Set([...prev, ...pending.map((a) => a.alertId)]))
  const unmuteCurrent = () => setMutedIds((prev) => without(prev, pending.map((a) => a.alertId)))

  const alert = pending[0]
  if (!alert) return null
  // 경고가 바뀌면 key로 새로 마운트해서 이전 경고의 평면도·조치 선택이 남지 않게 한다
  return (
    <DangerAlert key={alert.alertId} alert={alert} moreCount={pending.length - 1}
      area={areas.find((a) => a.areaId === alert.areaId)} nowMs={nowMs} onAcknowledge={acknowledge}
      alarm={alarm} onMute={muteCurrent} onUnmute={unmuteCurrent} />
  )
}

function without(set: ReadonlySet<string>, ids: string[]): ReadonlySet<string> {
  if (!ids.some((id) => set.has(id))) return set
  const next = new Set(set)
  for (const id of ids) next.delete(id)
  return next
}

interface AlertProps {
  alert: Alert
  moreCount: number
  area: AreaSummary | undefined
  nowMs: number
  onAcknowledge: Props['onAcknowledge']
  // off면 지금 떠 있는 경고의 소리를 모두 끈 상태
  alarm: AlarmState
  onMute: () => void
  onUnmute: () => void
}

function DangerAlert({ alert, moreCount, area, nowMs, onAcknowledge, alarm, onMute, onUnmute }: AlertProps) {
  const [snapshot, setSnapshot] = useState<AreaSnapshot | null>(null)
  const [cameras, setCameras] = useState<Camera[]>([])
  const [busy, setBusy] = useState(false)
  // 구역으로 이동하면 팝업을 오른쪽 아래로 접는다. 확인 전까지는 사라지지 않는다
  const [docked, setDocked] = useState(false)
  const confirmRef = useRef<HTMLButtonElement>(null)
  const [failedSrc, setFailedSrc] = useState<string>()
  const stage = stageOf(alert)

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
        <span className={`level-tag level-tag--${stage.tag}`}>{stage.text}</span>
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
            <p className="stage-line">
              <span className={`level-tag level-tag--${stage.tag}`}>지금 {stage.text}</span>
              {stage.tag === 'warning' && <span className="muted small">위험에서 주의로 내려왔습니다. 확인 전까지 닫히지 않습니다</span>}
              {stage.tag === 'ended' && <span className="muted small">상황은 끝났습니다. 아래 내용은 마지막 상태입니다</span>}
            </p>
            <h2 id="danger-title">{title}</h2>
            <span className="muted">{KIND_TEXT[alert.kind]}</span>
            {snapshot && alertBasis(alert, snapshot.objects) && <span className="basis-tag">{alertBasis(alert, snapshot.objects)}</span>}
          </div>
          <dl className="stat-grid">
            <div><dt>거리</dt><dd className="mono danger-text">{alert.distanceM !== undefined ? `${alert.distanceM.toFixed(2)} m` : '—'}</dd></div>
            <div><dt>예상 접촉</dt><dd className="mono danger-text">{alert.ttcS !== undefined ? `${alert.ttcS.toFixed(1)} s` : '—'}</dd></div>
            {/* 끝난 경고는 끝난 시각에서 멈춘다. 끝난 시각을 모르면 시간 대신 종료됨 */}
            <div><dt>{alert.active ? '지속' : '지속(종료)'}</dt><dd className="mono">{alert.active || alert.endedAtMs !== undefined ? `${(((alert.active ? nowMs : alert.endedAtMs!) - alert.startedAtMs) / 1000).toFixed(1)} s` : '종료됨'}</dd></div>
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

          {/* off: 지금 떠 있는 경고의 소리를 모두 끈 상태. 새 위험이 생기면 다시 울린다 */}
          <div className={`alarm-bar alarm-bar--${alarm === 'off' ? 'muted' : alarm}`} role="status">
            {alarm === 'playing' && <>
              <span className="grow">경고음 재생 중 · 확인하면 멈춥니다</span>
              <button type="button" className="btn" onClick={onMute}>현재 경고 소리 끄기</button>
            </>}
            {alarm === 'blocked' && <>
              <span className="grow">브라우저가 경고음을 막았습니다</span>
              <button type="button" className="btn btn--danger" onClick={() => void enableAudio()}>경고음 켜기</button>
            </>}
            {alarm === 'off' && <>
              <span className="grow">현재 경고의 소리를 껐습니다 · 새 위험이 생기면 다시 울립니다</span>
              <button type="button" className="btn" onClick={onUnmute}>다시 켜기</button>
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
          <p className="muted small center">확인 시각과 조치가 기록에 남습니다 · 위험이 끝나도 확인 전까지 닫히지 않습니다</p>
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
