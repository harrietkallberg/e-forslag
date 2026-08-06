import { useEffect, useMemo, useState } from 'react'
import { useNavigate, Link, Navigate, useLocation } from 'react-router-dom'
import { useMunicipalityMap } from '../hooks/useMunicipalityMap'
import { useMunicipality } from '../contexts/MunicipalityContext'
import { MunicipalityMap } from '../components/MunicipalityMap'
import { useProposals } from '../hooks/useProposals'
import { recordEfterfraganIfNeeded } from '../lib/recordEfterfraganIfNeeded'
import { radii } from '../theme'
import type { MunicipalityMapData, Proposal } from '../types'

const ROTATING_WORDS = [
  'mitt',
  'ditt',
  'grannens',
  'kompisens',
  'mormors',
  'farfars',
  'dotterns',
  'sonens',
  'farsans',
  'morsans',
  'kollegans'
]

// ── Färger — ändra bara här ──────────────────────────────────────────
const LANDING_COLORS = {
  // Beige (första blocket / hero)
  beigeHero: 'hsl(0, 0%, 97%)',            // Hero-sektion & toppbar
  beigeMap: 'hsl(0, 0%, 97%)',             // Halvcirkel bakom kartan
  beige: 'hsl(29 63% 98%)',                // Allmän beige / kräm

  // Plommon (text på beige, mörka ytor)
  plum: 'hsl(333 81% 28%)',                // Primär mörk plommontext
  plumMuted: 'hsl(333 81% 28% / 0.78)',    // Sekundär text / nav-länkar på beige
  plumFooter: 'hsl(0, 0%, 97%)',          // Footer-bakgrund
  beigeOnPlum: 'hsl(333 81% 28% / 0.78)',          // Ljus text på plommon (footer)

  // Orange accent
  orange: 'hsl(30 85% 65%)',               // Roterande ord, statistiksiffror
  orangeMoon: 'hsl(29 85% 90%)',           // Halvmåne — Så funkar det
  orangeStepBg: 'hsl(29 85% 90%)',         // Steg 3-cirkel
  orangeStepText: 'hsl(25 82% 33%)',       // Steg 3-text

  // Övriga ytor
  pageBg: 'hsl(0 0% 95%)',               // Sidans yttre bakgrund (under hero)
  surface: 'hsl(0 0% 100%)',               // Vita sektioner, kort
  surfaceInput: 'hsl(0 0% 100%)',         // Sökfält

  // Text på ljusa/vita ytor
  textHeading: 'hsl(333 38% 10%)',
  textBody: 'hsl(328 6% 45%)',
  textMeta: 'hsl(328 5% 52%)',

  // Kantlinjer & detaljer
  borderCard: 'hsl(336 19% 90%)',
  borderDropdown: 'hsl(325 33% 93%)',
  pillBg: 'hsl(325 33% 93%)',
  linkUnderline: 'hsl(325 33% 93%)',

  // Statusfärger (trending-kort)
  statusBlue: 'hsl(221 83% 53%)',
  statusAmber: 'hsl(32 95% 44%)',
  statusGreen: 'hsl(142 76% 36%)',
  statusRed: 'hsl(0 72% 51%)',
  statusGray: 'hsl(218 11% 65%)',
} as const
// ─────────────────────────────────────────────────────────────────────

function toMunicipalityLabel(safeName: string) {
  const firstPart = safeName.split('-')[0] || safeName
  return firstPart
    .split('_')
    .join(' ')
    .split(' ')
    .filter(Boolean)
    .map((segment) => segment.charAt(0).toUpperCase() + segment.slice(1))
    .join(' ')
}

function getStatusMeta(p: Proposal): { label: string; color: string } {
  if (p.voting_active) return { label: 'Röstning pågår', color: LANDING_COLORS.statusBlue }
  if ((p.progress_num ?? 0) <= 1) return { label: 'Avvisad', color: LANDING_COLORS.statusRed }
  if (p.progress_num === 2) return { label: 'Inkommen', color: LANDING_COLORS.statusBlue }
  if (p.progress_num === 3) return { label: 'Under beredning', color: LANDING_COLORS.statusAmber }
  const decision = (p.standardized_decision || '').toLowerCase()
  if (decision.includes('genomför')) return { label: 'Genomförs', color: LANDING_COLORS.statusGreen }
  if (decision.includes('avslag') || decision.includes('utreds ej')) {
    return { label: 'Avslutad', color: LANDING_COLORS.statusRed }
  }
  return { label: 'Avgjord', color: LANDING_COLORS.statusGray }
}

export default function Landing() {
  const navigate = useNavigate()
  const location = useLocation()
  const { mapData, inSystemData, loading, error } = useMunicipalityMap()
  const { proposals, loading: proposalsLoading } = useProposals(undefined, 1000)
  const { hemkommun, setHemkommun } = useMunicipality()

  const [searchQuery, setSearchQuery] = useState('')
  const [showDropdown, setShowDropdown] = useState(false)
  const [wordIndex, setWordIndex] = useState(0)
  const [isSliding, setIsSliding] = useState(false)

  useEffect(() => {
    const rotateTimer = window.setInterval(() => {
      setIsSliding(true)
      window.setTimeout(() => {
        setWordIndex((prev) => (prev + 1) % ROTATING_WORDS.length)
        setIsSliding(false)
      }, 650)
    }, 1700)
    return () => window.clearInterval(rotateTimer)
  }, [])

  const filteredResults = useMemo(() => {
    if (!searchQuery.trim()) return []
    return mapData.filter((m) =>
      m.proper_name.toLowerCase().includes(searchQuery.toLowerCase())
    )
  }, [searchQuery, mapData])

  const handleSelect = (m: MunicipalityMapData) => {
    setHemkommun(m.safe_name, m.proper_name)
    recordEfterfraganIfNeeded(m)
    navigate(`/forslag/${m.safe_name}`)
  }

  const rotatingPair = useMemo(
    () => [ROTATING_WORDS[wordIndex], ROTATING_WORDS[(wordIndex + 1) % ROTATING_WORDS.length]],
    [wordIndex]
  )

  const trending = useMemo(() => {
    return [...proposals]
      .sort((a, b) => (b.votes || 0) - (a.votes || 0))
      .slice(0, 10)
  }, [proposals])

  const trendingLoop = useMemo(() => [...trending, ...trending], [trending])

  const municipalityCount = useMemo(
    () => inSystemData.filter((m) => m.in_system).length,
    [inSystemData]
  )

  const proposalCount = proposals.length
  const totalVotes = useMemo(
    () => proposals.reduce((sum, p) => sum + (p.votes || 0), 0),
    [proposals]
  )

  // `/` is the home shortcut to Kommunsida; `/startsida` stays marketing (ADR 0004).
  if (hemkommun && location.pathname === '/') {
    return <Navigate to={`/forslag/${hemkommun}`} replace />
  }

  return (
    <div
      className="landing-page"
      style={{
        minHeight: '100vh',
        background: LANDING_COLORS.pageBg,
        overflowX: 'hidden',
        width: '100%',
        maxWidth: '100vw',
      }}
    >
      <style>
        {`
          .landing-page {
            overflow-x: hidden;
            max-width: 100vw;
          }
          @keyframes landingMarquee {
            from { transform: translateX(0); }
            to { transform: translateX(-50%); }
          }
          .landing-track {
            display: flex;
            gap: 16px;
            width: max-content;
            animation: landingMarquee 70s linear infinite;
          }
          .landing-track:hover {
            animation-play-state: paused;
          }
          .landing-hero-section {
            width: 100%;
            height: 100vh;
            height: 100dvh;
            display: flex;
            flex-direction: column;
            overflow: hidden;
            background: ${LANDING_COLORS.beigeHero};
            position: relative;
          }
          .landing-topbar {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 16px;
            width: 100%;
            box-sizing: border-box;
            padding: 14px clamp(20px, 4vw, 48px);
            flex-shrink: 0;
            background: ${LANDING_COLORS.beigeHero};
            border-bottom: 1px solid ${LANDING_COLORS.borderCard};
            position: relative;
            z-index: 2;
          }
          .landing-topbar-brand {
            font-size: clamp(17px, 2vw, 20px);
            font-weight: 700;
            letter-spacing: -0.02em;
            color: ${LANDING_COLORS.plumMuted};
          }
          .landing-topbar-nav {
            display: flex;
            align-items: center;
            gap: clamp(16px, 3vw, 28px);
          }
          .landing-topbar-link {
            background: transparent;
            border: none;
            color: ${LANDING_COLORS.plumMuted};
            font-size: clamp(12px, 1.5vw, 14px);
            cursor: pointer;
            padding: 0;
            white-space: nowrap;
          }
          .landing-topbar-link:hover {
            color: ${LANDING_COLORS.plum};
          }
          .landing-hero-body {
            flex: 1 1 0;
            min-height: 0;
            width: 100%;
            overflow: hidden;
            color: ${LANDING_COLORS.plum};
          }
          .landing-hero-inner {
            display: flex;
            width: 100%;
            height: 100%;
            min-height: 0;
            align-items: stretch;
            gap: 20px;
          }
          .landing-hero-copy {
            flex: 0 0 auto;
            max-width: 480px;
            width: min(480px, 38vw);
            padding-left: max(clamp(24px, 5vw, 48px), calc((100vw - 1200px) / 2 + clamp(24px, 5vw, 48px)));
            padding-right: 16px;
            display: flex;
            flex-direction: column;
            justify-content: center;
          }
          .landing-hero-map {
            flex: 1 1 0;
            min-width: 0;
            min-height: 0;
            height: 100%;
            position: relative;
            display: flex;
            align-items: center;
            justify-content: center;
            overflow: hidden;
            background: ${LANDING_COLORS.beigeMap};
            margin-right: clamp(100px, 12vw, 160px);
            padding-top: 10px;
            padding-bottom: 10px;
            box-sizing: border-box;
          }
          .landing-hero-map-inner {
            width: 108%;
            height: calc(100% - 8px);
            margin-left: -3%;
            margin-bottom: 12px;
          }
          .landing-steps-section {
            width: 100%;
            overflow: visible;
            padding: 24px 0 32px;
            background: ${LANDING_COLORS.surface};
          }
          .landing-steps-row {
            display: flex;
            align-items: stretch;
            gap: clamp(32px, 5vw, 56px);
            width: 100%;
            margin: 0;
            padding: 0;
            box-sizing: border-box;
          }
          .landing-steps-moon {
            background: ${LANDING_COLORS.orangeMoon};
            border-radius: 0 min(28vw, 320px) min(28vw, 320px) 0;
            width: 40vw;
            flex: 0 0 40vw;
            min-height: 460px;
            padding: 48px clamp(24px, 4vw, 48px) 48px clamp(24px, 5vw, 48px);
            box-sizing: border-box;
          }
          .landing-steps-heading {
            font-size: clamp(20px, 2.8vw, 28px);
            font-weight: 700;
            color: ${LANDING_COLORS.textHeading};
            margin-bottom: 36px;
          }
          .landing-steps-list {
            display: flex;
            flex-direction: column;
            gap: 44px;
          }
          .landing-step {
            display: flex;
            gap: 18px;
            align-items: flex-start;
          }
          .landing-step-circle {
            width: 48px;
            height: 48px;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 18px;
            font-weight: 700;
            flex: 0 0 auto;
          }
          .landing-step-title {
            font-size: clamp(17px, 2vw, 20px);
            font-weight: 600;
            color: ${LANDING_COLORS.textHeading};
            margin-bottom: 6px;
            line-height: 1.3;
          }
          .landing-step-text {
            font-size: clamp(15px, 1.7vw, 17px);
            color: ${LANDING_COLORS.textBody};
            line-height: 1.45;
            max-width: 420px;
          }
          .landing-step-offset-0 { padding-left: 8px; }
          .landing-step-offset-1 { padding-left: clamp(32px, 5vw, 56px); }
          .landing-step-offset-2 { padding-left: 8px; }
          .landing-eforslag-info {
            flex: 1;
            min-width: 0;
            display: flex;
            flex-direction: column;
            justify-content: center;
            padding: clamp(16px, 3vw, 32px) clamp(24px, 5vw, 48px) clamp(16px, 3vw, 32px) clamp(40px, 7vw, 96px);
            max-width: 720px;
          }
          .landing-eforslag-heading {
            font-size: clamp(20px, 2.5vw, 26px);
            font-weight: 700;
            color: ${LANDING_COLORS.textHeading};
            margin-bottom: 14px;
          }
          .landing-eforslag-text {
            font-size: clamp(15px, 1.7vw, 17px);
            color: ${LANDING_COLORS.textBody};
            line-height: 1.6;
            margin: 0;
            max-width: none;
          }
          .landing-eforslag-stats {
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 16px;
            margin-top: 28px;
            padding-top: 24px;
            border-top: 1px solid ${LANDING_COLORS.borderCard};
          }
          .landing-eforslag-stat-value {
            font-size: clamp(28px, 3.5vw, 36px);
            font-weight: 800;
            color: ${LANDING_COLORS.orange};
            line-height: 1.1;
          }
          .landing-eforslag-stat-label {
            font-size: 13px;
            color: ${LANDING_COLORS.textBody};
            margin-top: 6px;
            line-height: 1.35;
          }
          .landing-trending-section {
            background: ${LANDING_COLORS.surface};
            padding: clamp(32px, 5vw, 48px) 0 clamp(28px, 4vw, 40px);
            width: 100%;
            overflow: hidden;
            box-sizing: border-box;
          }
          .landing-footer {
            background: ${LANDING_COLORS.plumFooter};
            color: ${LANDING_COLORS.beigeOnPlum};
            padding: 48px clamp(24px, 5vw, 48px);
            width: 100%;
            box-sizing: border-box;
          }
          .landing-footer-inner {
            max-width: 1200px;
            margin: 0 auto;
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
            gap: 32px;
          }
          .landing-footer-title {
            font-size: 15px;
            font-weight: 700;
            margin-bottom: 14px;
          }
          .landing-footer-links {
            display: flex;
            flex-direction: column;
            gap: 10px;
          }
          .landing-footer-link {
            background: none;
            border: none;
            padding: 0;
            color: ${LANDING_COLORS.beigeOnPlum};
            font-size: 14px;
            text-align: left;
            cursor: pointer;
            text-decoration: none;
            opacity: 0.9;
          }
          .landing-footer-link:hover {
            color: ${LANDING_COLORS.beige};
            opacity: 1;
          }
          @media (max-width: 900px) {
            .landing-track {
              gap: 12px;
              animation-duration: 52s;
            }
            .landing-hero-section {
              height: auto !important;
              min-height: 0 !important;
              overflow: visible !important;
            }
            .landing-hero-body {
              flex: none !important;
              overflow: visible !important;
            }
            .landing-hero-inner {
              flex-direction: column;
              gap: 28px;
              height: auto !important;
            }
            .landing-hero-copy {
              width: 100% !important;
              max-width: none !important;
              padding-left: clamp(24px, 5vw, 48px) !important;
              padding-right: clamp(24px, 5vw, 48px) !important;
            }
            .landing-topbar {
              padding: 12px 18px;
            }
            .landing-hero-map {
              flex: none !important;
              width: 100% !important;
              height: min(72vw, 440px) !important;
              margin-right: 0 !important;
              padding-bottom: 16px !important;
            }
            .landing-hero-map-inner {
              width: 100% !important;
              height: 100% !important;
              margin-left: 0 !important;
              margin-bottom: 0 !important;
            }
            .landing-steps-section {
              overflow: hidden;
            }
            .landing-steps-row {
              flex-direction: column;
              padding: 0 clamp(24px, 5vw, 48px);
            }
            .landing-steps-moon {
              width: 92vw !important;
              max-width: 100% !important;
              flex: none !important;
              min-height: auto !important;
              border-radius: 0 210px 210px 0 !important;
              padding: 36px 48px 40px clamp(24px, 5vw, 48px) !important;
            }
            .landing-eforslag-info {
              padding: 8px clamp(24px, 5vw, 48px) 0 !important;
              max-width: none !important;
            }
            .landing-eforslag-stats {
              grid-template-columns: 1fr;
              gap: 20px;
            }
            .landing-step-offset-1 { padding-left: 44px !important; }
            .landing-step-text { max-width: none !important; }
          }
        `}
      </style>

      <section className="landing-hero-section">
        <header className="landing-topbar">
          <div className="landing-topbar-brand">Mitt Förslag</div>
          <nav className="landing-topbar-nav" aria-label="Sidnavigering">
            <button type="button" className="landing-topbar-link">
              Om projektet
            </button>
            <button type="button" className="landing-topbar-link">
              Kontakt
            </button>
          </nav>
        </header>

        <div className="landing-hero-body">
          <div className="landing-hero-inner">
            <div className="landing-hero-copy">
              <div
                style={{
                  fontSize: 'clamp(27px, 4vw, 38px)',
                  fontWeight: 800,
                  lineHeight: 'clamp(32px, 5.5vw, 58px)',
                  letterSpacing: '-0.01em',
                  marginBottom: 16,
                }}
              >
                <div>Hitta och rösta på</div>
                <div style={{ display: 'flex', alignItems: 'baseline', gap: 10, flexWrap: 'wrap' }}>
                  <span style={{ display: 'inline-block', overflow: 'hidden', height: '1.6em', width: 210 }}>
                    <span
                      style={{
                        display: 'block',
                        transform: `translateY(${isSliding ? '-1.6em' : '0'})`,
                        transition: isSliding ? 'transform .6s cubic-bezier(.65,0,.35,1)' : 'none',
                      }}
                    >
                      {rotatingPair.map((word) => (
                        <span
                          key={word}
                          style={{
                            display: 'block',
                            height: '1.6em',
                            lineHeight: '1.6em',
                            color: LANDING_COLORS.orange,
                            textAlign: 'right',
                          }}
                        >
                          {word}
                        </span>
                      ))}
                    </span>
                  </span>
                  <span>förslag</span>
                </div>
              </div>

              <p style={{ margin: '0 0 20px', maxWidth: 480, fontSize: 16, lineHeight: 1.55, opacity: 0.9 }}>
                Vi samlar medborgarförslag från ca 100 svenska kommuner på ett ställe — sök upp din
                kommun och se vad som är på gång, tvärs kommungränser.
              </p>

              <div style={{ position: 'relative', maxWidth: 460 }}>
                <input
                  type="text"
                  placeholder="Sök din kommun, t.ex. Göteborg..."
                  value={searchQuery}
                  onChange={(e) => {
                    setSearchQuery(e.target.value)
                    setShowDropdown(true)
                  }}
                  onFocus={() => setShowDropdown(true)}
                  style={{
                    width: '100%',
                    background: LANDING_COLORS.surfaceInput,
                    border: `1px solid ${LANDING_COLORS.borderCard}`,
                    borderRadius: 14,
                    padding: '14px 16px',
                    fontSize: 15,
                    color: LANDING_COLORS.plum,
                    outline: 'none'
                  }}
                />
                {showDropdown && filteredResults.length > 0 && (
                  <div
                    style={{
                      position: 'absolute',
                      left: 0,
                      right: 0,
                      top: '100%',
                      marginTop: 8,
                      maxHeight: 280,
                      overflowY: 'auto',
                      borderRadius: radii.l,
                      border: `1px solid ${LANDING_COLORS.borderCard}`,
                      background: LANDING_COLORS.surface,
                      zIndex: 10,
                    }}
                  >
                    {filteredResults.map((m) => (
                      <button
                        key={m.municipality_code}
                        onClick={() => handleSelect(m)}
                        style={{
                          width: '100%',
                          textAlign: 'left',
                          border: 'none',
                          borderBottom: `1px solid ${LANDING_COLORS.borderDropdown}`,
                          background: 'transparent',
                          padding: '11px 14px',
                          cursor: 'pointer',
                          fontSize: 14,
                          color: LANDING_COLORS.textHeading,
                        }}
                      >
                        {m.proper_name}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <div className="landing-hero-map">
              {loading ? (
                <p style={{ color: LANDING_COLORS.plum }}>Hämtar karta...</p>
              ) : error ? (
                <p style={{ color: LANDING_COLORS.plum, padding: 10, textAlign: 'center', maxWidth: 460 }}>
                  Kunde inte visa kartan: {error}
                </p>
              ) : (
                <div className="landing-hero-map-inner">
                  <MunicipalityMap
                    onMunicipalitySelect={(safeName) => {
                      const match = inSystemData.find((d) => d.safe_name === safeName)
                      if (match) handleSelect(match)
                    }}
                  />
                </div>
              )}
            </div>
          </div>
        </div>
      </section>

      <section className="landing-trending-section">
        <div style={{ padding: '0 clamp(18px, 4vw, 36px)', marginBottom: 18 }}>
          <div style={{ fontSize: 'clamp(15px, 2.5vw, 20px)', fontWeight: 700, color: LANDING_COLORS.textHeading }}>
            Trendar just nu
          </div>
          <div style={{ fontSize: 'clamp(12px, 1.9vw, 13.5px)', color: LANDING_COLORS.textBody }}>
            Mest röstade förslag nationellt
          </div>
        </div>

        <div
          style={{
            overflow: 'hidden',
            marginBottom: 20,
            maskImage:
              'linear-gradient(90deg, transparent, hsl(0 0% 0%) 36px, hsl(0 0% 0%) calc(100% - 36px), transparent)',
            WebkitMaskImage:
              'linear-gradient(90deg, transparent, hsl(0 0% 0%) 36px, hsl(0 0% 0%) calc(100% - 36px), transparent)',
          }}
        >
          <div className="landing-track">
            {trendingLoop.map((item, idx) => {
              const status = getStatusMeta(item)
              return (
                <button
                  key={`${item.id}-${idx}`}
                  onClick={() => navigate(`/utforska?forslag=${encodeURIComponent(item.id)}`)}
                  style={{
                    width: 300,
                    textAlign: 'left',
                    flex: '0 0 auto',
                    border: `1px solid ${LANDING_COLORS.borderCard}`,
                    borderRadius: 14,
                    padding: 18,
                    background: LANDING_COLORS.surface,
                    cursor: 'pointer',
                  }}
                >
                  <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 10, flexWrap: 'wrap' }}>
                    <span
                      style={{
                        fontSize: 11,
                        fontWeight: 700,
                        color: LANDING_COLORS.plum,
                        background: LANDING_COLORS.pillBg,
                        borderRadius: radii.pill,
                        padding: '3px 9px',
                      }}
                    >
                      {toMunicipalityLabel(item.municipality_safe_name)}
                    </span>
                    {item.amne ? (
                      <span
                        style={{
                          fontSize: 11,
                          fontWeight: 700,
                          color: LANDING_COLORS.plum,
                          background: LANDING_COLORS.pillBg,
                          borderRadius: radii.pill,
                          padding: '3px 9px',
                        }}
                      >
                        {item.amne}
                      </span>
                    ) : null}
                  </div>
                  <div style={{ fontSize: 15, fontWeight: 600, lineHeight: 1.35, color: LANDING_COLORS.textHeading, marginBottom: 8 }}>
                    {item.title}
                  </div>
                  <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, fontWeight: 600 }}>
                      <span
                        style={{
                          width: 7,
                          height: 7,
                          borderRadius: '50%',
                          background: status.color,
                          display: 'inline-block',
                        }}
                      />
                      {status.label}
                    </span>
                    <span style={{ fontSize: 12, color: LANDING_COLORS.textMeta }}>{item.votes || 0} röster</span>
                  </div>
                </button>
              )
            })}
          </div>
        </div>

        <div style={{ textAlign: 'center' }}>
          <button
            onClick={() => navigate('/utforska')}
            style={{
              background: 'transparent',
              border: 'none',
              color: LANDING_COLORS.plum,
              fontWeight: 700,
              fontSize: 14,
              borderBottom: `2px solid ${LANDING_COLORS.linkUnderline}`,
              paddingBottom: 2,
              cursor: 'pointer',
            }}
          >
            Utforska alla förslag i Sverige →
          </button>
        </div>
      </section>

      <section className="landing-steps-section">
        <div className="landing-steps-row">
          <div className="landing-steps-moon">
            <div className="landing-steps-heading">Så funkar det</div>
            <div className="landing-steps-list">
              {[
                {
                  number: '1',
                  title: 'Hitta förslag',
                  text: 'Sök din kommun eller bläddra nationellt',
                  bg: LANDING_COLORS.surface,
                  color: LANDING_COLORS.plum,
                  offsetClass: 'landing-step-offset-0',
                },
                {
                  number: '2',
                  title: 'Läs förslaget',
                  text: 'Se Status och antal röster',
                  bg: LANDING_COLORS.surface,
                  color: LANDING_COLORS.plum,
                  offsetClass: 'landing-step-offset-1',
                },
                {
                  number: '3',
                  title: 'Rösta — eller glo och sno',
                  text: 'Bor du här? Rösta direkt. Annars: glo och sno idén.',
                  bg: LANDING_COLORS.plum,
                  color: LANDING_COLORS.beige,
                  offsetClass: 'landing-step-offset-2',
                },
              ].map((step) => (
                <div key={step.number} className={`landing-step ${step.offsetClass}`}>
                  <div
                    className="landing-step-circle"
                    style={{ background: step.bg, color: step.color }}
                  >
                    {step.number}
                  </div>
                  <div>
                    <div className="landing-step-title">{step.title}</div>
                    <div className="landing-step-text">{step.text}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="landing-eforslag-info">
            <h2 className="landing-eforslag-heading">E-förslag i Sverige</h2>
            <p className="landing-eforslag-text">
              E-förslag (även kallat medborgarförslag) låter invånare lämna idéer och förslag direkt till
              kommunen — om tillräckligt många röstar kan förslaget tas vidare i den politiska processen.
              Kommuner beskriver och hanterar sina processer på olika sätt, med olika trösklar för antal
              röster och olika namn på tjänsten. Här samlar vi e-förslag från kommuner som publicerar dem
              öppet, så du kan hitta, jämföra och inspireras tvärs kommungränser — oavsett om du bor i
              kommunen eller bara vill ta med en idé vidare.
            </p>
            <div className="landing-eforslag-stats">
              <div>
                <div className="landing-eforslag-stat-value">
                  {loading ? '—' : municipalityCount}
                </div>
                <div className="landing-eforslag-stat-label">anslutna kommuner</div>
              </div>
              <div>
                <div className="landing-eforslag-stat-value">
                  {proposalsLoading ? '—' : proposalCount}
                </div>
                <div className="landing-eforslag-stat-label">förslag samlade</div>
              </div>
              <div>
                <div className="landing-eforslag-stat-value">
                  {proposalsLoading ? '—' : totalVotes}
                </div>
                <div className="landing-eforslag-stat-label">registrerade röster</div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <footer className="landing-footer">
        <div className="landing-footer-inner">
          <div>
            <div className="landing-footer-title">Utforska</div>
            <nav className="landing-footer-links" aria-label="Utforska">
              <Link to="/utforska" className="landing-footer-link">Alla förslag</Link>
              <button type="button" className="landing-footer-link" onClick={() => navigate('/')}>
                Hitta din kommun
              </button>
            </nav>
          </div>
          <div>
            <div className="landing-footer-title">Om oss</div>
            <nav className="landing-footer-links" aria-label="Om oss">
              <button type="button" className="landing-footer-link">Om projektet</button>
              <button type="button" className="landing-footer-link">Kontakt</button>
            </nav>
          </div>
        </div>
      </footer>
    </div>
  )
}