import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useUserProposals } from '../hooks/useUserProposals'
import { PageHeader } from '../components/PageHeader'
import { useTheme } from '../contexts/ThemeContext'

export default function UploadProposal() {
  const navigate = useNavigate()
  const { createUserProposal } = useUserProposals()
  const { colors } = useTheme()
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
          background: colors.background,
          zIndex: 0,
          pointerEvents: 'none',
        }}
      />
      <PageHeader
        title="Ladda Upp Förslag"
        subtitle="Skapa ett nytt medborgarförslag för Göteborgs Stad"
      />
      <div style={{ position: 'relative', zIndex: 1, minHeight: '100vh', paddingTop: 140 }}>
        <div style={{ padding: '24px', maxWidth: 720, margin: '0 auto', color: colors.text }}>
          <div
            style={{
              background: colors.cardBackground,
              border: `1px solid ${colors.cardBorder}`,
              borderRadius: 14,
              padding: 24,
              boxShadow: `0 2px 8px ${colors.shadow}`,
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
              color: colors.text,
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
              background: colors.inputBackground,
              color: colors.text,
              border: `1px solid ${colors.inputBorder}`,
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
              color: colors.text,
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
              background: colors.inputBackground,
              color: colors.text,
              border: `1px solid ${colors.inputBorder}`,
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
              background: submitting ? colors.textSecondary : colors.text,
              color: colors.background,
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
              color: colors.text,
              padding: '12px 24px',
              borderRadius: 10,
              fontSize: 15,
              fontWeight: 500,
              border: `1px solid ${colors.border}`,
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

