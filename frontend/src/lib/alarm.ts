import { useEffect, useState } from 'react'

// 위험 경고음. 파일 없이 Web Audio로 두 음을 만든다.
// 브라우저는 사용자가 페이지를 한 번 클릭하거나 키를 누르기 전에는 소리를 막는다.
// 그래서 첫 입력 때 미리 깨워 두고, 그래도 막혀 있으면 화면에서 "경고음 켜기"를 누르게 한다.

const REPEAT_MS = 1200
const TONES: [number, number][] = [[880, 0], [660, 0.22]] // [주파수 Hz, 시작 s]
const TONE_S = 0.2
const VOLUME = 0.25

let context: AudioContext | null = null

function audio() {
  context ??= new AudioContext()
  return context
}

// 첫 클릭·키 입력 때 소리를 깨워 둔다. 위험이 나기 전에 한 번이라도 누르면 경고음이 바로 울린다
export function unlockAudioOnFirstInput() {
  const unlock = () => {
    void audio().resume()
    window.removeEventListener('pointerdown', unlock)
    window.removeEventListener('keydown', unlock)
  }
  window.addEventListener('pointerdown', unlock)
  window.addEventListener('keydown', unlock)
}

// 버튼 클릭 안에서 불러야 한다
export async function enableAudio() {
  await audio().resume()
}

function beep(ctx: AudioContext) {
  const start = ctx.currentTime
  for (const [freq, offset] of TONES) {
    const osc = ctx.createOscillator()
    const gain = ctx.createGain()
    osc.type = 'square'
    osc.frequency.value = freq
    // 딸깍 소리가 나지 않게 짧게 키우고 줄인다
    gain.gain.setValueAtTime(0, start + offset)
    gain.gain.linearRampToValueAtTime(VOLUME, start + offset + 0.01)
    gain.gain.setValueAtTime(VOLUME, start + offset + TONE_S - 0.02)
    gain.gain.linearRampToValueAtTime(0, start + offset + TONE_S)
    osc.connect(gain).connect(ctx.destination)
    osc.start(start + offset)
    osc.stop(start + offset + TONE_S)
  }
}

export type AlarmState = 'off' | 'playing' | 'blocked' | 'muted'

// active인 동안 경고음을 반복한다. 소리가 막혀 있으면 'blocked'
export function useAlarm(active: boolean, muted: boolean): AlarmState {
  const [running, setRunning] = useState(() => context?.state === 'running')

  useEffect(() => {
    if (!active || muted) return
    const ctx = audio()
    const sync = () => setRunning(ctx.state === 'running')
    ctx.addEventListener('statechange', sync)
    // 이전에 페이지를 누른 적이 있으면 사용자 입력 없이도 깨어난다
    void ctx.resume().then(sync, sync)
    sync()
    const play = () => { if (ctx.state === 'running') beep(ctx) }
    play()
    const timer = setInterval(play, REPEAT_MS)
    return () => {
      clearInterval(timer)
      ctx.removeEventListener('statechange', sync)
    }
  }, [active, muted])

  if (!active) return 'off'
  if (muted) return 'muted'
  return running ? 'playing' : 'blocked'
}
