import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import FancyCatOps from './pages/FancyCatOps'
import Search from './pages/Search'

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Search />} />
      <Route path="/fancy-cat-ops/*" element={<FancyCatOps />} />
      {/* Old links to Startsida, Kommunsida and Hela Sverige land on the search. */}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  )
}
