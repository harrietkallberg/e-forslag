import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useUserProposals } from '../hooks/useUserProposals'
import { useTheme } from '../hooks/useTheme.tsx'
import { backgrounds, getColors, radii, shadows, spacing, typography } from '../theme'
import { TOP_NAV_HEIGHT } from '../components/TopNav'

export default function UploadProposal() {
  const navigate = useNavigate()
  const { createUserProposal } = useUserProposals()
  const { themeMode, setThemeMode } = useTheme()
  const colors = getColors(themeMode)
  
  const toggleTheme = () => {
    setThemeMode(themeMode === 'light' ? 'dark' : 'light')
  }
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
      {/* Theme Toggle - iOS Style Pill Switch */}
      <button
        onClick={toggleTheme}
        style={{
          position: 'fixed',
          top: spacing.lg,
          left: spacing.lg,
          zIndex: 100,
          width: 50,
          height: 28,
          borderRadius: 14,
          border: `1px solid ${colors.accentAmber}`,
          background: themeMode === 'dark' 
            ? 'hsl(38 92% 53% / 0.5)' 
            : 'hsl(38 92% 53% / 0.15)',
          backdropFilter: 'blur(20px) saturate(180%)',
          WebkitBackdropFilter: 'blur(20px) saturate(180%)',
          cursor: 'pointer',
          display: 'flex',
          alignItems: 'center',
          padding: 2,
          transition: 'all 0.3s ease',
          pointerEvents: 'auto',
          boxShadow: shadows.softCardLight(themeMode),
        }}
        title={themeMode === 'light' ? 'Växla till mörkt läge' : 'Växla till ljust läge'}
      >
        <div
          style={{
            width: 24,
            height: 24,
            borderRadius: '50%',
            background: colors.surfaceElevated,
            transform: themeMode === 'light' ? 'translateX(0)' : 'translateX(22px)',
            transition: 'transform 0.3s ease',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontSize: 12,
            color: themeMode === 'light' ? colors.textMuted : colors.accentAmber,
          }}
        >
          {themeMode === 'light' ? '☀' : '🌙'}
        </div>
      </button>
      <div
        style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          background: backgrounds.pageSoftVertical(themeMode),
          zIndex: 0,
          pointerEvents: 'none',
        }}
      />
      <div style={{ position: 'relative', zIndex: 1, minHeight: '100vh', paddingTop: TOP_NAV_HEIGHT + spacing.xl }}>
        <div
          style={{
            padding: `${spacing.xxxl}px`,
            maxWidth: 720,
            margin: '0 auto',
            color: colors.textDefault,
            fontFamily: typography.fontFamily,
          }}
        >
          {/* Header in content */}
          <div style={{ textAlign: 'center', marginBottom: spacing.xxxl }}>
            <h1
              style={{
                fontSize: typography.h1.size,
                lineHeight: typography.h1.lineHeight,
                fontWeight: typography.h1.weight,
                margin: '0 0 8px',
                color: colors.textDefault,
              }}
            >
              Ladda Upp Förslag
            </h1>
            <p
              style={{
                margin: 0,
                opacity: 0.7,
                fontSize: 14,
                color: colors.textDefault,
              }}
            >
              Skapa ett nytt medborgarförslag för Göteborgs Stad
            </p>
          </div>
          <div
            style={{
              background: colors.surfaceElevated,
              border: `1px solid ${colors.borderSubtle}`,
              borderRadius: radii.xl,
              padding: spacing.xxxl,
              boxShadow: shadows.softCardLight(themeMode),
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
              color: colors.textDefault,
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
              color: colors.textDefault,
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
              background: colors.errorBg,
              border: `1px solid ${colors.errorBorder}`,
              borderRadius: radii.m,
              color: colors.accentRed,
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
              background: submitting ? colors.primaryMuted : colors.primary,
              color: colors.textOnPrimary,
              padding: '12px 24px',
              borderRadius: radii.m,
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
              color: colors.textDefault,
              padding: '12px 24px',
              borderRadius: radii.m,
              fontSize: 15,
              fontWeight: 500,
              border: `1px solid ${colors.borderAccentSoft}`,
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

