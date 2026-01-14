import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useUserProposals } from '../hooks/useUserProposals'
import { PageHeader } from '../components/PageHeader'

export default function UploadProposal() {
  const navigate = useNavigate()
  const { createUserProposal } = useUserProposals()
  const [title, setTitle] = useState('')
  const [summary, setSummary] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)

    if (!title.trim()) {
      setError('Titel är obligatorisk')
      return
    }

    if (!summary.trim()) {
      setError('Beskrivning är obligatorisk')
      return
    }

    try {
      setSubmitting(true)
      await createUserProposal(title.trim(), summary.trim(), 'goteborg')
      navigate('/mina')
    } catch (err) {
      setError('Kunde inte skapa förslag. Försök igen.')
      console.error(err)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <>
      <div
        style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          background: 'linear-gradient(to bottom, #ffffff 0%, #ffffff 10%, rgba(15, 23, 42, 0.05) 15%, rgba(15, 23, 42, 0.02) 20%, rgba(255, 255, 255, 1) 30%, rgba(255, 255, 255, 1) 70%, rgba(15, 23, 42, 0.02) 80%, rgba(15, 23, 42, 0.05) 85%, #ffffff 90%, #ffffff 100%)',
          zIndex: 0,
          pointerEvents: 'none',
        }}
      />
      <PageHeader
        title="Ladda Upp Förslag"
        subtitle="Skapa ett nytt medborgarförslag för Göteborgs Stad"
      />
      <div style={{ position: 'relative', zIndex: 1, minHeight: '100vh', paddingTop: 120 }}>
        <div style={{ padding: '24px', maxWidth: 720, margin: '0 auto', color: '#0f172a' }}>
          <div
            style={{
              background: '#ffffff',
              border: '1px solid rgba(0,0,0,0.08)',
              borderRadius: 14,
              padding: 24,
              boxShadow: '0 2px 8px rgba(0,0,0,0.04)',
            }}
          >
            <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
        <div>
          <label
            htmlFor="title"
            style={{
              display: 'block',
              marginBottom: 8,
              fontSize: 14,
              fontWeight: 500,
              color: '#0f172a',
            }}
          >
            Titel *
          </label>
          <input
            id="title"
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="T.ex. 'Nya cykelvägar i centrum'"
            style={{
              width: '100%',
              padding: '12px 16px',
              border: '1px solid rgba(0,0,0,0.12)',
              borderRadius: 10,
              fontSize: 15,
              boxSizing: 'border-box',
            }}
            disabled={submitting}
          />
        </div>

        <div>
          <label
            htmlFor="summary"
            style={{
              display: 'block',
              marginBottom: 8,
              fontSize: 14,
              fontWeight: 500,
              color: '#0f172a',
            }}
          >
            Beskrivning *
          </label>
          <textarea
            id="summary"
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            placeholder="Beskriv ditt förslag i detalj..."
            rows={8}
            style={{
              width: '100%',
              padding: '12px 16px',
              border: '1px solid rgba(0,0,0,0.12)',
              borderRadius: 10,
              fontSize: 15,
              fontFamily: 'inherit',
              resize: 'vertical',
              boxSizing: 'border-box',
            }}
            disabled={submitting}
          />
        </div>

        {error && (
          <div
            style={{
              padding: 12,
              background: 'rgba(239, 68, 68, 0.1)',
              border: '1px solid rgba(239, 68, 68, 0.2)',
              borderRadius: 8,
              color: '#dc2626',
              fontSize: 14,
            }}
          >
            {error}
          </div>
        )}

        <div style={{ display: 'flex', gap: 12 }}>
          <button
            type="submit"
            disabled={submitting}
            style={{
              background: submitting ? 'rgba(15, 23, 42, 0.5)' : '#0f172a',
              color: '#ffffff',
              padding: '12px 24px',
              borderRadius: 10,
              fontSize: 15,
              fontWeight: 500,
              border: 'none',
              cursor: submitting ? 'not-allowed' : 'pointer',
              flex: 1,
            }}
          >
            {submitting ? 'Skapar...' : 'Skapa Förslag'}
          </button>
          <button
            type="button"
            onClick={() => navigate('/mina')}
            disabled={submitting}
            style={{
              background: 'transparent',
              color: '#0f172a',
              padding: '12px 24px',
              borderRadius: 10,
              fontSize: 15,
              fontWeight: 500,
              border: '1px solid rgba(0,0,0,0.12)',
              cursor: submitting ? 'not-allowed' : 'pointer',
            }}
          >
            Avbryt
          </button>
            </div>
          </form>
          </div>
        </div>
      </div>
    </>
  )
}

