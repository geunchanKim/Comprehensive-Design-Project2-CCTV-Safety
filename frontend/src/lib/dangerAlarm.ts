import type { Alert } from '../api/types'

// 위험 팝업과 경고음을 정하는 규칙. React 없이 테스트할 수 있게 컴포넌트에서 분리했다

// 지금 위험 단계이고 확인 전인 경고만 팝업에 띄운다. 주의로 내려가거나 끝나면 바로 닫힌다
export const needsConfirm = (a: Alert) => a.active && a.level === 'danger' && !a.acknowledged

// 팝업에 띄울 경고. 가장 오래된 것이 먼저
export const pendingDangers = (alerts: Alert[]) =>
  alerts.filter(needsConfirm).sort((a, b) => a.startedAtMs - b.startedAtMs)

// 소리를 끄지 않은 경고가 하나라도 있으면 울린다
export const isRinging = (pending: Alert[], mutedIds: ReadonlySet<string>) =>
  pending.some((a) => !mutedIds.has(a.alertId))

// 팝업에서 빠진 경고(확인·해제)를 끈 목록에서 뺀다. 같은 ID가 다시 위험해지면 또 울려야 한다.
// 뺄 것이 없으면 같은 Set을 돌려줘서 불필요한 다시 그리기를 막는다
export const pruneMuted = (mutedIds: ReadonlySet<string>, pending: Alert[]) =>
  without(mutedIds, [...mutedIds].filter((id) => !pending.some((a) => a.alertId === id)))

export const muteAll = (mutedIds: ReadonlySet<string>, pending: Alert[]): ReadonlySet<string> =>
  new Set([...mutedIds, ...pending.map((a) => a.alertId)])

export const unmuteAll = (mutedIds: ReadonlySet<string>, pending: Alert[]) =>
  without(mutedIds, pending.map((a) => a.alertId))

function without(set: ReadonlySet<string>, ids: string[]): ReadonlySet<string> {
  if (!ids.some((id) => set.has(id))) return set
  const next = new Set(set)
  for (const id of ids) next.delete(id)
  return next
}
