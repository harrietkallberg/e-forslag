import { useState, useRef, useEffect, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMunicipalityMap, type MunicipalityMapData } from '../hooks/useMunicipalityMap'
import { useMunicipality } from '../contexts/MunicipalityContext'
import { MunicipalityMap } from '../components/MunicipalityMap'
import { useTheme } from '../hooks/useTheme'
import { backgrounds, getColors, radii, shadows, spacing, typography } from '../theme'

function getMunicipalityDisplayName(code: string, inSystemData: MunicipalityMapData[]): string {
  // Find the municipality in the in-system data to get proper_name
  const municipality = inSystemData.find((m: MunicipalityMapData) => m.safe_name?.toLowerCase() === code.toLowerCase())
  return municipality?.proper_name || code.charAt(0).toUpperCase() + code.slice(1)
}

export default function Landing() {
  const navigate = useNavigate()
  const { themeMode, setThemeMode } = useTheme()
  const colors = getColors(themeMode)
  const { inSystemData, loading } = useMunicipalityMap()
  const { setMunicipality } = useMunicipality()
  
  // Extract safe_name from in-system municipalities (memoized to prevent infinite loops)
  const municipalities = useMemo(() => {
    return inSystemData
      .map((m) => m.safe_name)
      .filter((name): name is string => name !== null)
  }, [inSystemData])
  
  const toggleTheme = () => {
    setThemeMode(themeMode === 'light' ? 'dark' : 'light')
  }
  const [searchQuery, setSearchQuery] = useState('')
  const [filteredMunicipalities, setFilteredMunicipalities] = useState<string[]>([])
  const [showDropdown, setShowDropdown] = useState(false)
  const [showNotFound, setShowNotFound] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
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
      const displayName = getMunicipalityDisplayName(municipality, inSystemData).toLowerCase()
      return code.includes(query) || displayName.includes(query)
    })

    setFilteredMunicipalities(filtered)
    setShowDropdown(filtered.length > 0)
    setShowNotFound(false)
  }, [searchQuery, municipalities, inSystemData])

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
    if (!municipality) return
    
    // Validate and set municipality using context
    const result = setMunicipality(municipality, inSystemData)
    
    if (!result.success) {
      // Show error message if municipality is not in system
      setErrorMessage(result.error || 'Kommunen finns inte i systemet')
      setShowNotFound(true)
      setShowDropdown(false)
      return
    }
    
    // Clear search state and error
    setSearchQuery('')
    setShowDropdown(false)
    setShowNotFound(false)
    setErrorMessage(null)
    
    // Navigate immediately
    navigate('/forslag')
  }

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    
    if (!searchQuery.trim()) return

    const query = searchQuery.toLowerCase().trim()
    
    // Find exact match first, then partial match
    const found = municipalities.find((municipality) => {
      const code = municipality.toLowerCase()
      const displayName = getMunicipalityDisplayName(municipality, inSystemData).toLowerCase()
      return code === query || displayName === query
    }) || municipalities.find((municipality) => {
      const code = municipality.toLowerCase()
      const displayName = getMunicipalityDisplayName(municipality, inSystemData).toLowerCase()
      return code.includes(query) || displayName.includes(query)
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
          background: backgrounds.landing(themeMode),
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
          .search-input::placeholder {
            color: ${colors.textMuted};
            opacity: 1;
          }
        `}</style>
      </div>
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
            height: '100vh',
            position: 'relative',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            color: colors.textDefault,
            pointerEvents: 'auto',
            fontFamily: typography.fontFamily,
          }}
        >
          <div
            style={{
              width: '100%',
              height: '100%',
              display: 'flex',
              gap: spacing.xxxl,
              alignItems: 'flex-start',
              justifyContent: 'flex-start',
              paddingLeft: '5%',
              paddingTop: '15%',
            }}
          >
            {/* Search Section */}
            <div
              style={{
                width: 600,
                maxWidth: 700,
                display: 'flex',
                flexDirection: 'column',
                gap: spacing.lg,
              }}
            >
              <h1
                style={{
                  fontSize: typography.h1.size,
                  fontWeight: typography.h1.weight,
                  color: colors.textDefault,
                  textAlign: 'left',
                  margin: 0,
                  marginBottom: spacing.lg,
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
                setErrorMessage(null)
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault()
                  handleSearchSubmit(e as any)
                }
              }}
              placeholder="Sök efter din kommun..."
              disabled={loading}
              style={{
                width: '100%',
                padding: '16px 20px',
                fontSize: 18,
                background: colors.surfaceElevated,
                color: colors.textDefault,
                border: `2px solid ${colors.borderSoft}`,
                borderRadius: radii.l,
                outline: 'none',
                transition: 'border-color 0.2s, background-color 0.2s',
                boxShadow: shadows.softSticky(themeMode),
              }}
              className="search-input"
              onFocus={(e) => {
                e.target.style.borderColor = colors.accentBlue
                if (filteredMunicipalities.length > 0) {
                  setShowDropdown(true)
                }
              }}
              onBlur={(e) => {
                e.target.style.borderColor = colors.borderSoft
                // Delay closing dropdown to allow button clicks to register
                setTimeout(() => {
                  if (!dropdownRef.current?.contains(document.activeElement)) {
                    setShowDropdown(false)
                  }
                }, 200)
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
                  boxShadow: shadows.softCardLight(themeMode),
                  maxHeight: 300,
                  overflowY: 'auto',
                  zIndex: 1000,
                }}
              >
                {filteredMunicipalities.map((municipality) => (
                  <button
                    key={municipality}
                    type="button"
                    onMouseDown={(e) => {
                      e.preventDefault() // Prevent input blur before click
                    }}
                    onClick={() => {
                      handleMunicipalitySelect(municipality)
                    }}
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
                    {getMunicipalityDisplayName(municipality, inSystemData)}
                  </button>
                ))}
              </div>
            )}
          </div>

          {(showNotFound || errorMessage) && (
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
                {errorMessage || `Tyvärr, vi har inte ${searchQuery} i vårt system ännu.`}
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
            </div>

            {/* Map Section */}
            <div
              style={{
                position: 'absolute',
                right: '5%',
                top: '50%',
                transform: 'translateY(-50%)',
                width: 500,
                height: 600,
                background: colors.surfaceElevated,
                border: `1px solid ${colors.borderSoft}`,
                borderRadius: radii.l,
                padding: spacing.lg,
                boxShadow: shadows.softCardLight(themeMode),
              }}
            >
              <MunicipalityMap onMunicipalitySelect={handleMunicipalitySelect} />
            </div>
          </div>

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

