import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { ThemeProvider } from './contexts/ThemeContext'
import { Layout } from './components/Layout'
import Landing from './pages/Landing'
import Proposals from './pages/Proposals'
import Explore from './pages/Explore'
import Mina from './pages/Mina'
import UploadProposal from './pages/UploadProposal'
import Account from './pages/Account'

export default function App() {
  return (
    <ThemeProvider>
      <BrowserRouter>
        <Layout>
          <Routes>
            <Route path="/" element={<Landing />} />
            <Route path="/forslag" element={<Proposals />} />
            <Route path="/utforska" element={<Explore />} />
            <Route path="/mina" element={<Mina />} />
            <Route path="/uppladdning" element={<UploadProposal />} />
            <Route path="/konto" element={<Account />} />
          </Routes>
        </Layout>
      </BrowserRouter>
    </ThemeProvider>
  )
}
