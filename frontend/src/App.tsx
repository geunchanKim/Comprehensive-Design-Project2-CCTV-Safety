import { BrowserRouter, Route, Routes } from 'react-router'
import AppShell from './components/AppShell'
import AreaPage from './pages/AreaPage'
import NotFoundPage from './pages/NotFoundPage'
import OverviewPage from './pages/OverviewPage'
import PlaceholderPage from './pages/PlaceholderPage'
import SettingsPage from './pages/SettingsPage'

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppShell />}>
          <Route index element={<OverviewPage />} />
          <Route path="areas/:areaId" element={<AreaPage />} />
          <Route path="events" element={<PlaceholderPage title="이벤트 기록" />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}

export default App
