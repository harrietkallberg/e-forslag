import { useState, useRef, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMunicipalities } from '../hooks/useMunicipalities'
import { setUserMunicipality } from '../lib/userMunicipality'
import { backgrounds, colors, radii, shadows, spacing, typography } from '../theme'

const municipalityNames: Record<string, string> = {
  goteborg: 'Göteborg',
  falun: 'Falun',
  boden: 'Boden',
  pitea: 'Piteå',
  orust: 'Orust',
}

function getMunicipalityDisplayName(code: string): string {
  return municipalityNames[code.toLowerCase()] || code.charAt(0).toUpperCase() + code.slice(1)
}

export default function Landing() {
  const navigate = useNavigate()
  const { municipalities, loading } = useMunicipalities()
  const [searchQuery, setSearchQuery] = useState('')
  const [filteredMunicipalities, setFilteredMunicipalities] = useState<string[]>([])
  const [showDropdown, setShowDropdown] = useState(false)
  const [showNotFound, setShowNotFound] = useState(false)
  const searchInputRef = useRef<HTMLInputElement>(null)
  const dropdownRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!searchQuery.trim()) {
      setFilteredMunicipalities([])
      setShowDropdown(false)
      setShowNotFound(false)
      return
    }

    const query = searchQuery.toLowerCase().trim()
    const filtered = municipalities.filter((municipality) => {
      const code = municipality.toLowerCase()
      const displayName = getMunicipalityDisplayName(municipality).toLowerCase()
      return code.includes(query) || displayName.includes(query)
    })

    setFilteredMunicipalities(filtered)
    setShowDropdown(filtered.length > 0)
    setShowNotFound(false)
  }, [searchQuery, municipalities])

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node) &&
        searchInputRef.current &&
        !searchInputRef.current.contains(event.target as Node)
      ) {
        setShowDropdown(false)
      }
    }

    document.addEventListener('mousedown', handleClickOutside)
    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
    }
  }, [])

  const handleMunicipalitySelect = (municipality: string) => {
    setUserMunicipality(municipality)
    setSearchQuery('')
    setShowDropdown(false)
    navigate('/forslag')
  }

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    
    if (!searchQuery.trim()) return

    const query = searchQuery.toLowerCase().trim()
    const found = municipalities.find((municipality) => {
      const code = municipality.toLowerCase()
      const displayName = getMunicipalityDisplayName(municipality).toLowerCase()
      return code === query || displayName === query
    })

    if (found) {
      handleMunicipalitySelect(found)
    } else {
      setShowNotFound(true)
      setShowDropdown(false)
    }
  }

  useEffect(() => {
    const html = document.documentElement
    const body = document.body
    
    const originalHtmlOverflow = html.style.overflow
    const originalBodyOverflow = body.style.overflow
    
    html.style.overflow = 'hidden'
    body.style.overflow = 'hidden'
    
    return () => {
      html.style.overflow = originalHtmlOverflow
      body.style.overflow = originalBodyOverflow
    }
  }, [])

  return (
    <>
      <div
        style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          background: backgrounds.landing,
          zIndex: 0,
          pointerEvents: 'none',
          overflow: 'hidden',
        }}
      >
        <svg
          className="wave-svg"
          style={{
            position: 'absolute',
            bottom: 0,
            left: 0,
            width: '200%',
            height: '100%',
          }}
          viewBox="0 0 2400 800"
          preserveAspectRatio="none"
        >
          <defs>
            <linearGradient id="waveGradient1" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor={colors.accentAmber} />
              <stop offset="100%" stopColor={colors.accentAmber} />
            </linearGradient>
            <linearGradient id="waveGradient2" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="100%" stopColor={colors.surfaceBase} />
              <stop offset="100%" stopColor={colors.surfaceBase} />
            </linearGradient>
            <filter id="waveShadow1" x="-50%" y="-50%" width="200%" height="200%">
              <feDropShadow dx="0" dy="4" stdDeviation="8" floodColor="hsl(0 0% 0% / 0.15)" />
            </filter>
            <filter id="waveShadow2" x="-50%" y="-50%" width="200%" height="200%">
              <feDropShadow dx="0" dy="6" stdDeviation="10" floodColor="hsl(0 0% 0% / 0.12)" />
            </filter>
          </defs>
          <g className="wave-group-1">
            <path
              d="M0,480 Q200,465 400,470 T800,480 T1200,470 T1600,465 T2000,470 T2400,480 L2400,1200 L0,1200 Z"
              fill="url(#waveGradient1)"
              filter="url(#waveShadow1)"
            />
          </g>
          <g className="wave-group-2">
            <path
              d="M0,495 Q250,480 500,495 T1000,495 T1500,480 T2000,495 T2400,495 L2400,1200 L0,1200 Z"
              fill="url(#waveGradient2)"
              filter="url(#waveShadow2)"
            />
          </g>
        </svg>
        <style>{`
          .wave-svg {
            animation: waveMove 120s linear infinite;
          }
          .wave-group-1 {
            animation: waveFlow1 20s cubic-bezier(0.45, 0, 0.55, 1) infinite;
            transform-origin: center bottom;
          }
          .wave-group-2 {
            animation: waveFlow2 24s cubic-bezier(0.45, 0, 0.55, 1) infinite;
            transform-origin: center bottom;
          }
          @keyframes waveMove {
            0% {
              transform: translateX(0);
            }
            100% {
              transform: translateX(-50%);
            }
          }
          @keyframes waveFlow1 {
            0%, 100% {
              transform: scaleY(1) translateY(0) translateX(0);
            }
            25% {
              transform: scaleY(1.03) translateY(-4px) translateX(1px);
            }
            50% {
              transform: scaleY(1.01) translateY(-1px) translateX(-1px);
            }
            75% {
              transform: scaleY(1.02) translateY(-2px) translateX(0.5px);
            }
          }
          @keyframes waveFlow2 {
            0%, 100% {
              transform: scaleY(1) translateY(0) translateX(0);
            }
            25% {
              transform: scaleY(1.02) translateY(-5px) translateX(-1px);
            }
            50% {
              transform: scaleY(1.04) translateY(-9px) translateX(1px);
            }
            75% {
              transform: scaleY(1.03) translateY(-7px) translateX(-0.5px);
            }
          }
        `}</style>
      </div>
      <div
        style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          zIndex: 1,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          padding: '24px',
          overflow: 'hidden',
          pointerEvents: 'none',
        }}
      >
        <div
          style={{
            width: '100%',
            maxWidth: 600,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            gap: 32,
            color: colors.textDefault,
            marginTop: '-15vh',
            pointerEvents: 'auto',
            fontFamily: typography.fontFamily,
          }}
        >
          <h1
            style={{
              fontSize: typography.h1.size,
              fontWeight: typography.h1.weight,
              color: colors.textDefault,
              textAlign: 'center',
              margin: 0,
              lineHeight: typography.h1.lineHeight,
            }}
          >
            Sök efter din hemkommun och se vad dina grannar föreslår!
          </h1>

          <form
            onSubmit={handleSearchSubmit}
            style={{
              width: '100%',
              position: 'relative',
            }}
          >
          <div style={{ position: 'relative' }}>
            <input
              ref={searchInputRef}
              type="text"
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value)
                setShowNotFound(false)
              }}
              placeholder="Sök efter din kommun..."
              disabled={loading}
              style={{
                width: '100%',
                padding: '16px 20px',
                fontSize: 18,
                border: `2px solid ${colors.borderSoft}`,
                borderRadius: radii.l,
                outline: 'none',
                transition: 'border-color 0.2s',
                boxShadow: shadows.softSticky,
              }}
              onFocus={(e) => {
                e.target.style.borderColor = colors.accentBlue
                if (filteredMunicipalities.length > 0) {
                  setShowDropdown(true)
                }
              }}
              onBlur={(e) => {
                e.target.style.borderColor = colors.borderSoft
              }}
            />

            {showDropdown && filteredMunicipalities.length > 0 && (
              <div
                ref={dropdownRef}
                style={{
                  position: 'absolute',
                  top: '100%',
                  left: 0,
                  right: 0,
                  marginTop: 8,
                  background: colors.surfaceElevated,
                  border: `1px solid ${colors.borderSoft}`,
                  borderRadius: radii.l,
                  boxShadow: shadows.dropdown,
                  maxHeight: 300,
                  overflowY: 'auto',
                  zIndex: 1000,
                }}
              >
                {filteredMunicipalities.map((municipality) => (
                  <button
                    key={municipality}
                    type="button"
                    onClick={() => handleMunicipalitySelect(municipality)}
                    style={{
                      width: '100%',
                      padding: '12px 20px',
                      textAlign: 'left',
                      background: 'transparent',
                      border: 'none',
                      cursor: 'pointer',
                      fontSize: 16,
                      color: colors.textDefault,
                      transition: 'background-color 0.15s',
                    }}
                    onMouseEnter={(e) => {
                      e.currentTarget.style.backgroundColor = colors.surfaceOverlay
                    }}
                    onMouseLeave={(e) => {
                      e.currentTarget.style.backgroundColor = 'transparent'
                    }}
                  >
                    {getMunicipalityDisplayName(municipality)}
                  </button>
                ))}
              </div>
            )}
          </div>

          {showNotFound && (
            <div
              style={{
                marginTop: 16,
                padding: 20,
                background: colors.errorBg,
                border: `1px solid ${colors.errorBorder}`,
                borderRadius: radii.l,
                textAlign: 'center',
              }}
            >
              <p
                style={{
                  margin: '0 0 12px 0',
                  fontSize: 16,
                  color: colors.errorText,
                  fontWeight: 500,
                }}
              >
                Tyvärr, vi har inte {searchQuery} i vårt system ännu.
              </p>
              <p
                style={{
                  margin: 0,
                  fontSize: 14,
                  color: colors.errorTextSoft,
                  opacity: 0.8,
                }}
              >
                Besök{' '}
                <button
                  type="button"
                  onClick={() => navigate('/utforska')}
                  style={{
                    background: 'transparent',
                    border: 'none',
                    color: colors.accentBlue,
                    textDecoration: 'underline',
                    cursor: 'pointer',
                    fontSize: 14,
                    fontWeight: 500,
                  }}
                >
                  Utforska-sidan
                </button>{' '}
                för att se alla tillgängliga kommuner.
              </p>
            </div>
          )}
        </form>

          <p
            style={{
              color: colors.textSubtle,
              fontSize: 14,
              margin: 0,
              minHeight: '20px',
              lineHeight: '20px',
              opacity: loading ? 1 : 0,
              transition: 'opacity 0.2s',
            }}
          >
            Laddar kommuner...
          </p>
        </div>
      </div>
    </>
  )
}

