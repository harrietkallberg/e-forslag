import { BrowserRouter, Outlet, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { PatternTest } from './components/PatternTest'
import Explore from './pages/Explore'
import FancyCatOps from './pages/FancyCatOps'
import Landing from './pages/Landing'
import Proposals from './pages/Proposals'

function VisitorShell() {
  return (
    <Layout>
      <Outlet />
    </Layout>
  )
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/fancy-cat-ops/*" element={<FancyCatOps />} />
      <Route element={<VisitorShell />}>
        <Route path="/" element={<Landing />} />
        <Route path="/startsida" element={<Landing />} />
        <Route path="/forslag/:municipality_safe_name" element={<Proposals />} />
        <Route path="/utforska" element={<Explore />} />
        <Route path="/pattern-test" element={<PatternTest />} />
      </Route>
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
