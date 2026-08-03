import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { Layout } from './components/Layout'
import Landing from './pages/Landing'
import Proposals from './pages/Proposals'
import Explore from './pages/Explore'
import { PatternTest } from './components/PatternTest'

export default function App() {
  return (
    <BrowserRouter>
      <Layout>
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/startsida" element={<Landing />} />
          <Route path="/forslag/:municipality_safe_name" element={<Proposals />} />
          <Route path="/utforska" element={<Explore />} />
          <Route path="/pattern-test" element={<PatternTest />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  )
}
