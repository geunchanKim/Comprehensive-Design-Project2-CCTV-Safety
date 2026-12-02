import { useEffect, useRef, useState, type MouseEvent, type PointerEvent } from 'react'
import { getFloorMapping } from '../api/floorMapping'
import { getZones, putZones, ZonesError, type RiskZone, type ZonesWithVersion } from '../api/zones'
import { pickFloor, polygonProblem, toImage, type FloorMapping, type Point } from '../lib/floorMapping'
import './SettingsPage.css'

// 카메라 사진 위에서 바닥을 클릭해 위험구역을 그리고 서버에 저장한다.
// 바닥 변환은 서버(GET /dashboard/floor-mapping)가 세션 카메라 보정값으로 계산해 준다.
// 찍은 점은 바닥 좌표(m)로 들고 있어서, 다른 카메라 사진으로 바꿔도 같은 구역이 그 사진 위에 다시 그려진다.

// 사진은 저장소에 없다. 보정 때와 같은 해상도·화각의 캡처를 이 폴더에 넣는다
const PHOTO_DIR = '/zone-select'
type CameraId = string
type Message = { kind: 'error' | 'ok' | 'info'; text: string }

const SESSION_ID = import.meta.env.VITE_SESSION_ID as string | undefined

export default function SettingsPage() {
  const [mapping, setMapping] = useState<FloorMapping | null>(null)
  const [mappingError, setMappingError] = useState<string | null>(null)
  const [cameraId, setCameraId] = useState<CameraId>('cam1')
  // 사진은 저장소에 없으므로 빠져 있을 수 있다. 없으면 넣을 곳을 안내한다
  const [missingImages, setMissingImages] = useState<Record<CameraId, boolean>>({})
  const [draft, setDraft] = useState<Point[]>([])
  const [name, setName] = useState('')
  const [distance, setDistance] = useState('0.5')
  const [server, setServer] = useState<ZonesWithVersion | null>(null)
  const [serverError, setServerError] = useState<string | null>(null)
  const [message, setMessage] = useState<Message | null>(null)
  const [saving, setSaving] = useState(false)
  // 고치는 중인 저장 구역. 그 구역의 점을 초안으로 불러와 같은 zone_id로 다시 저장한다
  const [editingId, setEditingId] = useState<string | null>(null)
  // 삭제 확인을 기다리는 구역
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const svgRef = useRef<SVGSVGElement>(null)
  // 끌고 있는 점. 끌기가 끝난 직후의 click은 새 점으로 치지 않는다
  const dragRef = useRef<{ index: number; origin: Point; blocked: boolean } | null>(null)
  const skipClickRef = useRef(false)

  useEffect(() => {
    const ctrl = new AbortController()
    getFloorMapping(ctrl.signal)
      .then((data) => {
        setMapping(data)
        // 서버가 주는 카메라 중 첫 번째를 고른다
        setCameraId((id) => (data.cameras[id] ? id : Object.keys(data.cameras).sort()[0] ?? id))
      })
      .catch((e: Error) => { if (e.name !== 'AbortError') setMappingError(e.message) })
    getZones(ctrl.signal)
      .then(setServer)
      .catch((e: Error) => { if (e.name !== 'AbortError') setServerError(e.message) })
    return () => ctrl.abort()
  }, [])

  const reloadZones = async () => {
    try {
      setServer(await getZones())
      setServerError(null)
    } catch (e) {
      setServerError((e as Error).message)
    }
  }

  // 화면 크기와 상관없이 클릭 위치를 사진 좌표(1920×1080)로 바꾼다
  const toPixel = (e: MouseEvent): Point | null => {
    const ctm = svgRef.current?.getScreenCTM()
    if (!ctm) return null
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(ctm.inverse())
    return [p.x, p.y]
  }

  const onClick = (e: MouseEvent<SVGSVGElement>) => {
    if (skipClickRef.current) {
      skipClickRef.current = false
      return
    }
    const pixel = toPixel(e)
    if (!mapping || !pixel) return
    const result = pickFloor(mapping, cameraId, pixel, draft)
    if (!result.ok) {
      setMessage({ kind: 'error', text: result.reason })
      return
    }
    setDraft([...draft, result.floor])
    setMessage(null)
  }

  // 찍은 점 끌어서 옮기기. 바닥이 아닌 곳에서 놓으면 원래 자리로 되돌린다
  const startDrag = (index: number) => (e: PointerEvent<SVGGElement>) => {
    if (saving) return
    e.stopPropagation()
    svgRef.current?.setPointerCapture(e.pointerId)
    dragRef.current = { index, origin: draft[index], blocked: false }
  }

  const onPointerMove = (e: PointerEvent<SVGSVGElement>) => {
    const drag = dragRef.current
    const pixel = toPixel(e)
    if (!drag || !mapping || !pixel) return
    const result = pickFloor(mapping, cameraId, pixel, draft.filter((_, i) => i !== drag.index))
    drag.blocked = !result.ok
    if (result.ok) setDraft(draft.map((p, i) => (i === drag.index ? result.floor : p)))
  }

  const endDrag = () => {
    const drag = dragRef.current
    if (!drag) return
    dragRef.current = null
    // 바로 뒤따르는 click만 막고, click이 오지 않아도 다음 클릭은 정상 처리되게 곧 푼다
    skipClickRef.current = true
    setTimeout(() => { skipClickRef.current = false }, 0)
    if (drag.blocked) setDraft((d) => d.map((p, i) => (i === drag.index ? drag.origin : p)))
    setMessage(drag.blocked ? { kind: 'error', text: '바닥이 아닌 곳이라 점을 원래 자리로 되돌렸습니다' } : null)
  }

  const frameMismatch = mapping && server && server.zoneSet.coordinate_frame_id !== mapping.coordinate_frame_id
    ? `서버 좌표계(${server.zoneSet.coordinate_frame_id})와 사진 변환 좌표계(${mapping.coordinate_frame_id})가 다릅니다. 이 세션에는 저장할 수 없습니다`
    : null
  const distanceM = Number(distance)
  const formProblem = polygonProblem(draft)
    ?? (name.trim() === '' ? '구역 이름을 입력해 주세요' : null)
    ?? (name.trim().length > 128 ? '구역 이름은 128자까지 쓸 수 있습니다' : null)
    ?? (distance.trim() === '' || !Number.isFinite(distanceM) || distanceM < 0 ? '주의 거리는 0 이상의 숫자로 입력해 주세요' : null)

  const resetDraft = () => {
    setDraft([])
    setName('')
    setDistance('0.5')
    setEditingId(null)
  }

  // 서버 구역 목록을 바꾼다. 직전에 최신 목록과 버전을 다시 받아 그 위에 change를 적용한다.
  // PUT은 구역 전체를 바꾸므로 다른 구역도 함께 보낸다. 실패하면 찍은 점은 그대로 둔다
  const commit = async (change: (zones: RiskZone[]) => RiskZone[], done: () => void) => {
    if (!mapping) return
    setSaving(true)
    setMessage(null)
    try {
      const latest = await getZones()
      if (latest.zoneSet.coordinate_frame_id !== mapping.coordinate_frame_id) {
        setServer(latest)
        return
      }
      await putZones({ ...latest.zoneSet, zones: change(latest.zoneSet.zones) }, latest.etag)
      done()
      await reloadZones()
    } catch (e) {
      setMessage({ kind: 'error', text: (e as Error).message })
      if (e instanceof ZonesError && e.status === 412) await reloadZones()
    } finally {
      setSaving(false)
    }
  }

  const save = () => {
    if (formProblem || frameMismatch) return
    const fields = { name: name.trim(), vertices: draft, warning_distance_m: distanceM } // 첫 점을 끝에 다시 넣지 않는다
    const editing = editingId
    return commit((zones) => {
      if (!editing) return [...zones, { zone_id: `zone-${Date.now()}`, enabled: true, ...fields }]
      if (!zones.some((z) => z.zone_id === editing)) {
        throw new Error('그 사이 다른 사람이 이 구역을 지웠습니다. 수정 취소 후 새 구역으로 저장해 주세요')
      }
      return zones.map((z) => (z.zone_id === editing ? { ...z, ...fields } : z))
    }, () => {
      resetDraft()
      setMessage({ kind: 'ok', text: `"${fields.name}" 구역을 ${editing ? '수정' : '저장'}했습니다. 관제 지도에는 재생이 시작되고 첫 데이터가 온 뒤 나타납니다` })
    })
  }

  const startEdit = (zone: RiskZone) => {
    setEditingId(zone.zone_id)
    setDraft(zone.vertices.map(([x, y]): Point => [x, y]))
    setName(zone.name)
    setDistance(String(zone.warning_distance_m))
    setDeletingId(null)
    setMessage({ kind: 'info', text: `"${zone.name}" 구역을 고치는 중입니다. 점을 끌어 옮기거나 다시 찍은 뒤 수정 저장을 누르세요` })
  }

  const remove = (zone: RiskZone) => commit((zones) => zones.filter((z) => z.zone_id !== zone.zone_id), () => {
    if (editingId === zone.zone_id) resetDraft()
    setDeletingId(null)
    setMessage({ kind: 'ok', text: `"${zone.name}" 구역을 삭제했습니다` })
  })

  const savedZones = server?.zoneSet.zones ?? []
  const draftImage = mapping ? draft.map((p) => toImage(mapping, cameraId, [p])?.[0] ?? null) : []
  const draftHidden = draftImage.some((p) => p === null)
  const draftVisible = draftImage.filter((p): p is Point => p !== null)

  return (
    <div className="page">
      <header className="topbar">
        <h1 className="grow">사업장·구역 설정</h1>
        <span className="chip small">
          <span className="muted">세션</span> <span className="mono">{SESSION_ID ?? '서버 기본 설정'}</span>
        </span>
      </header>

      {mappingError && <p className="zone-message zone-message--error" role="alert">{mappingError}</p>}

      <div className="zone-layout">
        <section className="card" aria-label="카메라 사진에서 구역 고르기">
          <div className="card__head">
            <h2 className="grow">구역 그리기</h2>
            {Object.keys(mapping?.cameras ?? {}).sort().map((id) => (
              <button key={id} type="button" className="toggle" aria-pressed={cameraId === id} onClick={() => setCameraId(id)}>
                {id.toUpperCase()}
              </button>
            ))}
          </div>
          <p className="muted small">
            벽이나 물건이 아니라 <b>바닥에 닿는 곳</b>을 둘레를 따라 순서대로 클릭하세요. 3개 이상, 네 모서리(4개)를 추천합니다. 찍은 점은 끌어서 옮길 수 있습니다.
            {mapping?.distortion_corrected === false && ' 렌즈 왜곡은 반영하지 않은 근사라서 사진 가장자리일수록 위치 오차가 커집니다.'}
          </p>
          <div className="zone-canvas">
            {mapping ? (
              <svg ref={svgRef} viewBox={`0 0 ${mapping.image_size[0]} ${mapping.image_size[1]}`} onClick={onClick}
                onPointerMove={onPointerMove} onPointerUp={endDrag} onPointerCancel={endDrag}
                role="img" aria-label={`${cameraId.toUpperCase()} 사진. 바닥을 클릭해 구역 점을 찍습니다`}>
                <image href={`${PHOTO_DIR}/${mapping.cameras[cameraId].image}`} width={mapping.image_size[0]} height={mapping.image_size[1]}
                  onError={() => setMissingImages((m) => ({ ...m, [cameraId]: true }))}
                  onLoad={() => setMissingImages((m) => ({ ...m, [cameraId]: false }))} />
                {savedZones.filter((z) => z.zone_id !== editingId).map((z) => {
                  const pts = toImage(mapping, cameraId, z.vertices)
                  if (!pts) return null
                  const [cx, cy] = centroid(pts)
                  return (
                    <g key={z.zone_id} className={`zone-saved${z.enabled ? '' : ' zone-saved--off'}`}>
                      <polygon points={pts.map((p) => p.join(',')).join(' ')} />
                      <text x={cx} y={cy}>{z.name}</text>
                    </g>
                  )
                })}
                {!draftHidden && draftVisible.length > 0 && (
                  <g className="zone-draft">
                    {draftVisible.length >= 3 && <polygon points={draftVisible.map((p) => p.join(',')).join(' ')} />}
                    <polyline points={draftVisible.map((p) => p.join(',')).join(' ')} />
                    {draftVisible.map(([x, y], i) => (
                      <g key={i} className="zone-vertex" onPointerDown={startDrag(i)}>
                        {/* 잡기 쉽게 보이는 점보다 넓은 투명 영역을 둔다 */}
                        <circle className="zone-vertex__hit" cx={x} cy={y} r={32} />
                        <circle cx={x} cy={y} r={14} />
                        <text x={x} y={y}>{i + 1}</text>
                      </g>
                    ))}
                  </g>
                )}
              </svg>
            ) : (
              <div className="placeholder-box">{mappingError ? '사진을 표시할 수 없습니다' : '사진 불러오는 중…'}</div>
            )}
          </div>
          {mapping && missingImages[cameraId] && (
            <p className="zone-message zone-message--error" role="alert">
              {cameraId.toUpperCase()} 사진이 없습니다. 사진은 저장소에 올리지 않으므로, 이 세션 보정 때와 같은 해상도·화각으로 찍은
              <code> {mapping.cameras[cameraId].image}</code>를 <code>frontend/public/zone-select/</code>에 넣어 주세요.
            </p>
          )}
          {draftHidden && <p className="zone-message zone-message--info">찍은 구역이 {cameraId.toUpperCase()}에서는 보이지 않는 위치입니다.</p>}
        </section>

        <aside className="zone-side">
          <section className={`card${editingId ? ' zone-editing' : ''}`} aria-label={editingId ? '구역 수정' : '새 구역'}>
            <h2>{editingId ? '구역 수정' : '새 구역'} <span className="muted mono small">점 {draft.length}개</span></h2>
            <div className="btn-row">
              <button type="button" className="btn" onClick={() => setDraft(draft.slice(0, -1))} disabled={draft.length === 0 || saving}>되돌리기</button>
              <button type="button" className="btn" onClick={() => setDraft([])} disabled={draft.length === 0 || saving}>전체 지우기</button>
              {editingId && (
                <button type="button" className="btn" onClick={() => { resetDraft(); setMessage(null) }} disabled={saving}>수정 취소</button>
              )}
            </div>
            {draft.length === 0 && <p className="muted small">왼쪽 사진에서 바닥을 클릭해 첫 점을 찍으세요.</p>}
            <label className="field">
              구역 이름
              <input value={name} onChange={(e) => setName(e.target.value)} maxLength={128} placeholder="예: 지게차 통로" />
            </label>
            <label className="field">
              주의 거리 (m)
              <input type="number" inputMode="decimal" min={0} step={0.1} value={distance} onChange={(e) => setDistance(e.target.value)} />
            </label>
            {draft.length > 0 && (
              <ol className="zone-points mono small">
                {draft.map(([x, y], i) => <li key={i}>{i + 1}. ({x.toFixed(2)}, {y.toFixed(2)}) m</li>)}
              </ol>
            )}
            <button type="button" className="btn btn--large zone-save" onClick={save}
              disabled={saving || !mapping || formProblem !== null || frameMismatch !== null}>
              {saving ? '저장 중…' : editingId ? '수정 저장' : '서버에 저장'}
            </button>
            {(frameMismatch ?? (draft.length > 0 ? formProblem : null)) && (
              <p className="muted small">{frameMismatch ?? formProblem}</p>
            )}
            {message && <p className={`zone-message zone-message--${message.kind}`} role={message.kind === 'error' ? 'alert' : 'status'}>{message.text}</p>}
          </section>

          <section className="card" aria-label="저장된 구역">
            <div className="card__head">
              <h2 className="grow">저장된 구역 <span className="muted mono small">{savedZones.length}</span></h2>
              <button type="button" className="btn" onClick={reloadZones}>다시 불러오기</button>
            </div>
            {serverError && <p className="zone-message zone-message--error">{serverError}</p>}
            {!serverError && !server && <p className="muted small">불러오는 중…</p>}
            {server && savedZones.length === 0 && <p className="muted small">저장된 구역이 없습니다.</p>}
            <ul className="zone-list">
              {savedZones.map((z) => (
                <li key={z.zone_id} className={z.zone_id === editingId ? 'zone-list__editing' : undefined}>
                  <div className="zone-list__info">
                    <b>{z.name}</b>
                    <span className="muted small">
                      주의 {z.warning_distance_m} m · 점 {z.vertices.length}개
                      {!z.enabled && ' · 꺼짐'}
                      {z.zone_id === editingId && ' · 수정 중'}
                      {mapping && !toImage(mapping, cameraId, z.vertices) && ` · ${cameraId.toUpperCase()}에서 안 보임`}
                    </span>
                  </div>
                  {deletingId === z.zone_id ? (
                    <div className="btn-row">
                      <button type="button" className="btn btn--danger" onClick={() => remove(z)} disabled={saving}>삭제</button>
                      <button type="button" className="btn" onClick={() => setDeletingId(null)} disabled={saving}>취소</button>
                    </div>
                  ) : (
                    <div className="btn-row">
                      <button type="button" className="btn" onClick={() => startEdit(z)} disabled={saving || z.zone_id === editingId || !mapping}>수정</button>
                      <button type="button" className="btn btn--ghost" onClick={() => setDeletingId(z.zone_id)} disabled={saving}>삭제</button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </section>
        </aside>
      </div>
    </div>
  )
}

function centroid(points: Point[]): Point {
  const sx = points.reduce((s, p) => s + p[0], 0)
  const sy = points.reduce((s, p) => s + p[1], 0)
  return [sx / points.length, sy / points.length]
}
