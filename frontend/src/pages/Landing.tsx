import { useState, useRef, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMunicipalities } from '../hooks/useMunicipalities'
import { setUserMunicipality } from '../lib/userMunicipality'

// Municipality name mappings for display
const municipalityNames: Record<string, string> = {
  goteborg: 'Göteborg',
  falun: 'Falun',
  boden: 'Boden',
  pitea: 'Piteå',
  orust: 'Orust',
  // Add more as needed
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

  // Filter municipalities based on search query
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

  // Close dropdown when clicking outside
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

  // Disable scrolling on landing page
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
      {/* Wave animation background */}
      <div
        style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          background: '#ffffff',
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
              <stop offset="0%" stopColor="rgba(34, 139, 34, 0.15)" />
              <stop offset="50%" stopColor="rgba(34, 139, 34, 0.08)" />
              <stop offset="100%" stopColor="rgba(255, 255, 255, 0)" />
            </linearGradient>
            <linearGradient id="waveGradient2" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor="rgba(34, 139, 34, 0.12)" />
              <stop offset="50%" stopColor="rgba(34, 139, 34, 0.06)" />
              <stop offset="100%" stopColor="rgba(255, 255, 255, 0)" />
            </linearGradient>
            <linearGradient id="roadGradient" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor="#8B7355" />
              <stop offset="50%" stopColor="#6B5D4F" />
              <stop offset="100%" stopColor="#5A4A3A" />
            </linearGradient>
            <pattern id="roadTexture" patternUnits="userSpaceOnUse" width="4" height="4">
              <rect width="4" height="4" fill="#8B7355" />
              <line x1="0" y1="2" x2="4" y2="2" stroke="#6B5D4F" strokeWidth="0.5" opacity="0.3" />
            </pattern>
          </defs>
          {/* Forest green waves - less wavy, positioned higher, extended for seamless loop */}
          <g className="wave-group-1">
            <path
              d="M0,470 Q150,460 300,470 T600,470 T900,470 T1200,470 T1500,470 T1800,470 T2100,470 T2400,470 L2400,800 L0,800 Z"
              fill="url(#waveGradient1)"
            />
          </g>
          <g className="wave-group-2">
            <path
              d="M0,490 Q200,480 400,490 T800,490 T1200,490 T1600,480 T2000,490 T2400,490 L2400,800 L0,800 Z"
              fill="url(#waveGradient2)"
              opacity="0.7"
            />
          </g>
          {/* Dirt road - static brown band (no animation), positioned higher with more gap from waves */}
          <rect
            x="0"
            y="550"
            width="2400"
            height="50"
            fill="url(#roadGradient)"
            opacity="0.9"
          />
          <rect
            x="0"
            y="550"
            width="2400"
            height="50"
            fill="url(#roadTexture)"
            opacity="0.4"
          />
          {/* Road center line - animated with waves, extended for seamless loop */}
          <g className="road-line-group">
            <path
              d="M0,575 L4800,575"
              stroke="#D4A574"
              strokeWidth="2"
              strokeDasharray="10,10"
              fill="none"
              opacity="0.6"
            />
          </g>
        </svg>
        <style>{`
          .wave-svg {
            animation: waveMove 60s linear infinite;
          }
          .road-line-group {
            animation: waveMove 60s linear infinite;
          }
          .wave-group-1 {
            animation: waveFlow 18s ease-in-out infinite;
            transform-origin: center bottom;
          }
          .wave-group-2 {
            animation: waveFlow 21s ease-in-out infinite reverse;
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
          @keyframes waveFlow {
            0%, 100% {
              transform: scaleY(1) translateY(0);
            }
            50% {
              transform: scaleY(1.05) translateY(-10px);
            }
          }
        `}</style>
      </div>
      <div
        style={{
          position: 'relative',
          zIndex: 1,
          height: '100vh',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          padding: '24px',
          overflow: 'hidden',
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
            color: '#0f172a',
            marginTop: '-15vh',
          }}
        >
          {/* Title */}
          <h1
            style={{
              fontSize: 36,
              fontWeight: 700,
              color: '#0f172a',
              textAlign: 'center',
              margin: 0,
              lineHeight: 1.2,
            }}
          >
            Sök efter din hemkommun och se vad dina grannar föreslår!
          </h1>

          {/* Search form */}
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
                border: '2px solid rgba(0,0,0,0.1)',
                borderRadius: 12,
                outline: 'none',
                transition: 'border-color 0.2s',
                boxShadow: '0 4px 12px rgba(0,0,0,0.08)',
              }}
              onFocus={(e) => {
                e.target.style.borderColor = '#3b82f6'
                if (filteredMunicipalities.length > 0) {
                  setShowDropdown(true)
                }
              }}
              onBlur={(e) => {
                e.target.style.borderColor = 'rgba(0,0,0,0.1)'
              }}
            />

            {/* Dropdown with suggestions */}
            {showDropdown && filteredMunicipalities.length > 0 && (
              <div
                ref={dropdownRef}
                style={{
                  position: 'absolute',
                  top: '100%',
                  left: 0,
                  right: 0,
                  marginTop: 8,
                  background: '#ffffff',
                  border: '1px solid rgba(0,0,0,0.1)',
                  borderRadius: 12,
                  boxShadow: '0 8px 24px rgba(0,0,0,0.12)',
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
                      color: '#0f172a',
                      transition: 'background-color 0.15s',
                    }}
                    onMouseEnter={(e) => {
                      e.currentTarget.style.backgroundColor = 'rgba(0,0,0,0.04)'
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

          {/* Not found message */}
          {showNotFound && (
            <div
              style={{
                marginTop: 16,
                padding: 20,
                background: '#fef2f2',
                border: '1px solid #fecaca',
                borderRadius: 12,
                textAlign: 'center',
              }}
            >
              <p
                style={{
                  margin: '0 0 12px 0',
                  fontSize: 16,
                  color: '#991b1b',
                  fontWeight: 500,
                }}
              >
                Tyvärr, vi har inte {searchQuery} i vårt system ännu.
              </p>
              <p
                style={{
                  margin: 0,
                  fontSize: 14,
                  color: '#7f1d1d',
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
                    color: '#3b82f6',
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

          {loading && (
            <p style={{ color: '#64748b', fontSize: 14 }}>Laddar kommuner...</p>
          )}
        </div>
      </div>
    </>
  )
}

