import { useEffect, useState } from 'react'

const RETRY_MS = 3000

// 불러오지 못한 영상 주소를 기억하고, 다시 열리는지 몇 초마다 확인한다.
// 확인은 화면 밖 이미지로 해서, 그동안 대체 화면(안내 문구·평면도)이 깜빡이지 않는다
export function useStreamRetry(src: string | undefined) {
  const [failedSrc, setFailedSrc] = useState<string>()
  const failed = src !== undefined && failedSrc === src

  useEffect(() => {
    if (!failed) return
    let probe: HTMLImageElement | undefined
    const stop = () => {
      if (!probe) return
      probe.onload = null
      // MJPEG은 연결이 계속 열려 있으므로 주소를 지워서 끊는다 (중계 서버의 시청자 제한)
      probe.removeAttribute('src')
      probe = undefined
    }
    const timer = setInterval(() => {
      stop()
      probe = new Image()
      probe.onload = () => {
        stop()
        setFailedSrc(undefined)
      }
      probe.src = src
    }, RETRY_MS)
    return () => {
      clearInterval(timer)
      stop()
    }
  }, [failed, src])

  return { failed, onError: () => setFailedSrc(src) }
}
