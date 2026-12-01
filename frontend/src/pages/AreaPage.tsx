import { Fragment, useState } from 'react'
import { Link, useParams } from 'react-router'
import { dataSource } from '../api/source'
import type { AreaSnapshot, Camera, ClassInfo, ZoneState } from '../api/types'
import AlertCard from '../components/AlertCard'
import CameraFeed from '../components/CameraFeed'
import { useShell } from '../hooks/useShell'
import FloorPlan, { type FloorPlanLayers } from '../components/FloorPlan'
import { usePolling } from '../hooks/usePolling'
import { alertBasis, alertTitle, formatClock, objectName, PPE_ITEMS, PPE_STATUS_TEXT, ppeStatus } from '../lib/safety'

const LAYER_LABELS: [keyof FloorPlanLayers, string][] = [['trail', '이동 궤적'], ['fov', '카메라 시야'], ['zones', '구역']]
const ZONE_TEXT: Record<ZoneState['status'], string> = { outside: '밖', warning: '접근', intrusion: '진입', unknown: '미판단' }
const EVALUATED_TEXT = { collision: '충돌', zone: '위험 구역', vest: '안전조끼', helmet: '안전모' }

// 구역이 바뀌면 key로 다시 마운트해서 이전 구역 데이터가 남지 않게 한다
export default function AreaPage() {
  const { areaId = 'A' } = useParams()
  return <AreaView key={areaId} areaId={areaId} />
}

function AreaView({ areaId }: { areaId: string }) {
  const { nowMs, areas, acknowledge } = useShell()
  const [snapshot, refresh] = usePolling((signal) => dataSource.getAreaSnapshot(areaId, signal), 500)
  // 카메라는 snapshot과 따로 polling한다. snapshot이 204(데이터 대기)여도 연결 상태는 갱신된다
  const [cameraPoll] = usePolling((signal) => dataSource.listCameras(areaId, signal), 500)
  const cameras = cameraPoll.state === 'ok' ? cameraPoll.data : []
  const [layers, setLayers] = useState<FloorPlanLayers>({ trail: true, fov: true, zones: true })
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const summary = areas.find((a) => a.areaId === areaId)

  if (snapshot.state === 'loading') return <p className="page-message">불러오는 중…</p>
  if (snapshot.state === 'error') {
    const noData = snapshot.detail === 'no data' || (snapshot.detail.includes('204') && snapshot.detail.includes('No Content'))
    return (
      <div className="page">
        {cameras.length > 0 && <div className="chip-row"><CameraChips cameras={cameras} /></div>}
        <p className="page-message">{noData ? '구역 데이터가 없습니다.' : `구역 데이터를 불러오지 못했습니다: ${snapshot.detail}`}</p>
      </div>
    )
  }

  const { config, classes, objects, alerts, evaluated, capturedAtMs, staleAfterMs } = snapshot.data
  // 마지막 snapshot이 기준보다 오래되면 화면이 멈춘 것. 안전으로 보이지 않게 표시한다
  const stale = nowMs - capturedAtMs > staleAfterMs
  const notEvaluated = (Object.keys(EVALUATED_TEXT) as (keyof typeof EVALUATED_TEXT)[]).filter((k) => !evaluated[k])
  const titleOf = (a: AreaSnapshot['alerts'][number]) => alertTitle(a, objects, config.zones, classes)
  const sorted = [...alerts].sort((a, b) => (a.level === b.level ? a.startedAtMs - b.startedAtMs : a.level === 'danger' ? -1 : 1))
  const danger = sorted.find((a) => a.level === 'danger')
  const warningCount = alerts.filter((a) => a.level === 'warning').length
  const dangerCount = alerts.filter((a) => a.level === 'danger').length
  // 경고에 걸린 객체가 각 카메라 영상 속 몇 번인지. 카메라 칸 강조에 쓴다 (위험이 먼저 정렬돼 있다)
  const cameraAlerts = new Map<string, { level: 'warning' | 'danger'; labels: string[] }>()
  for (const a of sorted) {
    for (const o of objects.filter((x) => x.objectId === a.object1Id || x.objectId === a.object2Id)) {
      for (const [cam, track] of Object.entries(o.cameraTracks)) {
        const entry = cameraAlerts.get(cam) ?? { level: a.level, labels: [] }
        // 위험이 있는 카메라에는 위험 객체만 적는다
        if (entry.level !== a.level) continue
        const label = `${objectName(o, classes)} = 영상 #${track}`
        if (!entry.labels.includes(label)) entry.labels.push(label)
        cameraAlerts.set(cam, entry)
      }
    }
  }
  const people = objects.filter((o) => o.cls === 'person')
  const others = objects.filter((o) => o.cls !== 'person')
  const selected = objects.find((o) => o.objectId === (selectedId ?? people[0]?.objectId))

  const ack = async (alertId: string) => {
    await acknowledge(alertId, null)
    refresh()
  }

  return (
    <div className="page page--fit">
      <header className="topbar">
        <div className="grow">
          <nav aria-label="경로" className="muted small"><Link to="/">전체 현황</Link> › 구역 {areaId}</nav>
          <h1>{config.name}</h1>
        </div>
        <div className="chip-row">
          <TrustStatus cameras={cameras} areaOffline={summary?.status === 'offline'} staleS={stale ? (nowMs - capturedAtMs) / 1000 : null}
            notEvaluated={notEvaluated.map((k) => EVALUATED_TEXT[k])} />
          <span className="mono clock">{formatClock(nowMs)}</span>
        </div>
      </header>

      {danger && (
        <div className="risk-banner" role="status">
          <span className="danger-text"><b>위험</b></span>
          <span className="grow">
            {titleOf(danger)}
            {danger.distanceM !== undefined && <> · 거리 <b className="mono">{danger.distanceM.toFixed(2)} m</b></>}
            {danger.ttcS !== undefined && <> · 예상 접촉 <b className="mono">{danger.ttcS.toFixed(1)} s</b></>}
          </span>
          <button type="button" className="btn btn--ghost" onClick={() => setSelectedId(danger.object1Id ?? null)}>위치 보기</button>
        </div>
      )}

      <section className="kpis" aria-label="구역 요약">
        <div className="kpi"><span className="muted small">현재 인원</span><span className="kpi__value mono">{people.length}<small> 명</small></span></div>
        <div className="kpi">
          <span className="muted small">추적 중인 객체</span>
          <span className="kpi__value mono">{others.length}<small> 개</small></span>
          <span className="muted small">{countByClass(others.map((o) => o.cls), classes)}</span>
        </div>
        <div className="kpi"><span className="muted small">주의</span><span className={`kpi__value mono${warningCount > 0 ? ' warning-text' : ''}`}>{warningCount}</span></div>
        <div className={`kpi${dangerCount > 0 ? ' kpi--danger' : ''}`}><span className="muted small">위험</span><span className={`kpi__value mono${dangerCount > 0 ? ' danger-text' : ''}`}>{dangerCount}</span></div>
      </section>

      {/* 왼쪽 카메라 영상 / 가운데 평면도 / 오른쪽 경고. 좁은 화면에서는 위아래로 쌓인다 */}
      <div className="area-layout">
        <section className="camera-column" aria-label="카메라 영상">
          {cameras.length === 0
            ? <p className="card muted small">{cameraPoll.state === 'loading' ? '카메라 정보를 불러오는 중…' : '카메라 정보가 없습니다.'}</p>
            : cameras.map((c) => <CameraFeed key={c.cameraId} camera={c} alert={cameraAlerts.get(c.cameraId)} />)}
        </section>

        <section className="card floor-plan-card" aria-label="평면도">
          <div className="card__head">
            <h2 className="grow">구역 평면도 <span className="muted mono small">{(config.bounds.xMax - config.bounds.xMin).toFixed(1)} × {(config.bounds.yMax - config.bounds.yMin).toFixed(1)} m</span></h2>
            {LAYER_LABELS.map(([key, text]) => (
              <button key={key} type="button" className="toggle" aria-pressed={layers[key]}
                onClick={() => setLayers((l) => ({ ...l, [key]: !l[key] }))}>{text}</button>
            ))}
          </div>
          <FloorPlan label={`${config.name} 평면도`} config={config} cameras={cameras} classes={classes} objects={objects}
            alerts={alerts} layers={layers} selectedId={selected?.objectId ?? null} onSelect={setSelectedId} stale={stale} />
          <Legend classes={classes} />
        </section>

        <aside className="side-panel">
          <section className="card alert-list-card" aria-label="이 구역 경고">
            <h2>이 구역 경고 <span className="muted mono">{alerts.length}</span></h2>
            {sorted.length === 0 && <p className="muted small">진행 중인 경고가 없습니다.</p>}
            {sorted.map((a) => (
              <AlertCard key={a.alertId} alert={a} title={titleOf(a)} nowMs={nowMs} basis={alertBasis(a, objects)}
                onLocate={a.object1Id !== undefined ? () => setSelectedId(a.object1Id ?? null) : undefined}
                onAcknowledge={() => ack(a.alertId)} />
            ))}
          </section>

          {selected && (
            <section className="card" aria-label="선택 객체">
              <h2>{objectName(selected, classes)} <span className="muted small">선택됨</span></h2>
              <dl className="detail-list">
                <dt>위치 (x, y)</dt><dd className="mono">{selected.world.x.toFixed(2)}, {selected.world.y.toFixed(2)} m</dd>
                <dt>속도</dt><dd className="mono">{selected.velocity ? `${Math.hypot(selected.velocity.x, selected.velocity.y).toFixed(2)} m/s` : '—'}</dd>
                <dt>카메라 track</dt>
                <dd className="mono">
                  {selected.positionSource === 'held'
                    ? <span className="muted">마지막 위치 (지금 안 보임)</span>
                    : <>
                        {Object.entries(selected.cameraTracks).map(([cam, track]) => `${cam} #${track}`).join(' · ')}
                        {selected.positionSource === 'single_camera' && ' (한 카메라)'}
                      </>}
                </dd>
                {/* 보호구는 evaluated가 아니라 사람별 status로 판단한다. 오래된 snapshot은 미판단 */}
                {selected.cls === 'person' && PPE_ITEMS.map(([key, name]) => {
                  const status = ppeStatus(selected[key], stale)
                  const confidence = selected[key].confidence
                  return (
                    <Fragment key={key}>
                      <dt>{name}</dt>
                      <dd className={status === 'not_wearing' ? 'warning-text' : status === 'unknown' ? 'muted' : undefined}>
                        {PPE_STATUS_TEXT[status]}
                        {status !== 'unknown' && confidence !== null && <span className="muted mono small"> {Math.round(confidence * 100)}%</span>}
                      </dd>
                    </Fragment>
                  )
                })}
                {selected.zoneStates.map((zs) => (
                  <Fragment key={zs.zoneId}>
                    <dt>{config.zones.find((z) => z.zoneId === zs.zoneId)?.name ?? zs.zoneId}</dt>
                    <dd>
                      {evaluated.zone ? ZONE_TEXT[zs.status] : '미판단'}
                      {evaluated.zone && zs.distanceM !== null && <span className="muted mono small"> {zs.distanceM.toFixed(2)} m</span>}
                    </dd>
                  </Fragment>
                ))}
              </dl>
            </section>
          )}
        </aside>
      </div>
    </div>
  )
}

// 지금 화면을 얼마나 믿을 수 있는지 한 줄로 보여준다. 경고가 없을 때 안전한 것인지 못 본 것인지 구분한다
function TrustStatus({ cameras, areaOffline, staleS, notEvaluated }: {
  cameras: Camera[]; areaOffline: boolean; staleS: number | null; notEvaluated: string[]
}) {
  const names = (list: Camera[]) => list.map((c) => c.cameraId.toUpperCase()).join('·')
  const down = cameras.filter((c) => c.online === false)
  const unknown = cameras.filter((c) => c.online === null)
  const blind: string[] = []
  const limited: string[] = []
  if (staleS !== null) blind.push(`화면 갱신 ${staleS.toFixed(0)}초 멈춤`)
  if ((cameras.length > 0 && down.length === cameras.length) || (areaOffline && down.length === 0)) blind.push('카메라 끊김')
  else if (down.length > 0) limited.push(`${names(down)} 끊김 · 위치 오차 큼`)
  if (unknown.length > 0) limited.push(`${names(unknown)} 상태 미확인`)
  if (cameras.length === 0 && !areaOffline) limited.push('카메라 정보 없음')
  if (notEvaluated.length > 0) limited.push(`미판단: ${notEvaluated.join(' · ')}`)
  const level = blind.length > 0 ? 'blind' : limited.length > 0 ? 'limited' : 'ok'
  const detail = level === 'ok' ? `카메라 ${cameras.length}대 연결 · 모든 판정 켜짐` : [...blind, ...limited].join(' · ')
  return (
    <div className={`trust trust--${level}`} role="status" title={level === 'ok' ? undefined : '경고가 없어도 안전하다는 뜻이 아닙니다'}>
      <span className={`status-dot status-dot--${level === 'ok' ? 'ok' : level === 'limited' ? 'warning' : 'danger'}`} aria-hidden="true" />
      <b>{{ ok: '감시 정상', limited: '일부 제한', blind: '감시 불가' }[level]}</b>
      <span className="trust__detail">{detail}</span>
    </div>
  )
}

// online null은 heartbeat 미수신(상태 미확인). false(끊김)와 구분한다
function CameraChips({ cameras }: { cameras: Camera[] }) {
  return cameras.map((c) => (
    <span key={c.cameraId} className="chip">
      <span className={`status-dot status-dot--${c.online === true ? 'ok' : c.online === false ? 'offline' : 'unknown'}`} aria-hidden="true" />
      {c.cameraId.toUpperCase()} {c.online === true ? '연결' : c.online === false ? '끊김' : '상태 미확인'}
    </span>
  ))
}

function countByClass(list: string[], classes: ClassInfo[]) {
  const counts = new Map<string, number>()
  for (const cls of list) counts.set(cls, (counts.get(cls) ?? 0) + 1)
  return [...counts].map(([cls, n]) => `${classes.find((c) => c.cls === cls)?.label ?? cls} ${n}`).join(' · ')
}

function Legend({ classes }: { classes: ClassInfo[] }) {
  return (
    <ul className="legend" aria-label="범례">
      {classes.map((c) => (
        <li key={c.cls}><span className={`legend__shape legend__shape--${c.shape} ${c.protected ? 'legend__shape--protected' : ''}`} />{c.label}</li>
      ))}
      <li><span className="legend__shape legend__shape--single" />한 카메라만 봄 (추정 오차)</li>
      <li><span className="legend__shape legend__shape--held" />가려짐 · 마지막 관측 위치</li>
      <li><span className="legend__line legend__line--warning" />주의</li>
      <li><span className="legend__line legend__line--danger" />위험</li>
      <li><span className="legend__zone" />위험 구역</li>
      {PPE_ITEMS.map(([key, name, short]) => <li key={key}><span className="legend__ppe">{short}</span>{name} 미착용</li>)}
    </ul>
  )
}
