import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './app.css'
import App from './App.tsx'
import { unlockAudioOnFirstInput } from './lib/alarm'

// 위험 경고음이 막히지 않게 첫 클릭·키 입력 때 소리를 깨워 둔다
unlockAudioOnFirstInput()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
