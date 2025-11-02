import { BrowserRouter, Routes, Route} from 'react-router-dom'
import Proposals from './pages/Proposals'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Proposals />} />
      </Routes>
    </BrowserRouter>
  )
}
