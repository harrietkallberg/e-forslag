import { useState, useRef, useEffect, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMunicipalities } from '../hooks/useMunicipalities'
import { setUserMunicipality } from '../lib/userMunicipality'
import house1Svg from '../lib/houses/house1.svg?raw'
import house2Svg from '../lib/houses/house2.svg?raw'
import house3Svg from '../lib/houses/house3.svg?raw'
import house4Svg from '../lib/houses/house4.svg?raw'
import house5Svg from '../lib/houses/house5.svg?raw'
import house6Svg from '../lib/houses/house6.svg?raw'

const municipalityNames: Record<string, string> = {
  goteborg: 'Göteborg',
  falun: 'Falun',
  boden: 'Boden',
  pitea: 'Piteå',
  orust: 'Orust',
}

const houseSvgs = [house1Svg, house2Svg, house3Svg, house4Svg, house5Svg, house6Svg]

function getMunicipalityDisplayName(code: string): string {
  return municipalityNames[code.toLowerCase()] || code.charAt(0).toUpperCase() + code.slice(1)
}

function HouseSVG({ x, y, scale = 0.15, houseIndex }: { x: number; y: number; scale?: number; houseIndex: number }) {
  const selectedHouse = houseIndex % 6
  const svgContent = houseSvgs[selectedHouse]
  
  const parser = new DOMParser()
  const svgDoc = parser.parseFromString(svgContent, 'image/svg+xml')
  const svgElement = svgDoc.querySelector('svg')
  if (!svgElement) return null
  
  const paths: React.ReactElement[] = []
  svgElement.querySelectorAll('path').forEach((path) => {
    const fill = path.getAttribute('fill')
    if (fill === '#ffffff' || fill === 'white') return
    
    const pathProps: any = {}
    Array.from(path.attributes).forEach((attr) => {
      const camelName = attr.name.replace(/-([a-z])/g, (g) => g[1].toUpperCase())
      
      if (camelName === 'strokeWidth') {
        pathProps[camelName] = parseFloat(attr.value)
      } else if (camelName === 'fillRule') {
        pathProps[camelName] = attr.value === 'evenodd' ? 'evenodd' : 'nonzero'
      } else if (camelName === 'strokeLinejoin' || camelName === 'strokeLinecap') {
        pathProps[camelName] = attr.value
      } else {
        pathProps[camelName] = attr.value
      }
    })
    
    const originalFill = path.getAttribute('fill')
    if (originalFill !== null) {
      pathProps.fill = originalFill
    } else if (pathProps.stroke) {
      pathProps.fill = 'none'
    }
    if (!pathProps.fill && !pathProps.stroke) return
    
    paths.push(<path key={paths.length} {...pathProps} />)
  })
  
  return (
    <g transform={`translate(${x}, ${y}) scale(${scale})`}>
      {paths}
    </g>
  )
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

  const roadUpperEdge = 550
  const housePositions = useMemo(() => {
    const count = 6
    const spacing = 350
    const startX = 200
    const houseWidth = 150
    return Array.from({ length: count }, (_, i) => ({
      x: startX + i * (spacing + houseWidth),
      y: roadUpperEdge - 80,
    }))
  }, [])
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
              <stop offset="0%" stopColor="#7a9163" />
              <stop offset="100%" stopColor="#7a9163" />
            </linearGradient>
            <linearGradient id="waveGradient2" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor="#4f7b58" />
              <stop offset="100%" stopColor="#4f7b58" />
            </linearGradient>
            <linearGradient id="roadGradient" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor="#ece0a6" />
              <stop offset="100%" stopColor="#ece0a6" />
            </linearGradient>
            <pattern id="roadTexture" patternUnits="userSpaceOnUse" width="4" height="4">
              <rect width="4" height="4" fill="transparent" />
              <line x1="0" y1="2" x2="4" y2="2" stroke="#ece0a0" strokeWidth="0.5" opacity="0.3" />
            </pattern>
          </defs>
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
            />
          </g>
          <g className="scenery-group">
            {housePositions.map((pos, i) => (
              <HouseSVG key={`house-${i}`} x={pos.x} y={pos.y} scale={0.15} houseIndex={i} />
            ))}
          </g>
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
          <g className="road-line-group">
            <path
              d="M0,575 L4800,575"
              stroke="#ffffff"
              strokeWidth="2"
              strokeDasharray="10,10"
              fill="none"
              opacity="0.5"
            />
          </g>
        </svg>
        <style>{`
          .wave-svg {
            animation: waveMove 120s linear infinite;
          }
          .scenery-group {
            animation: waveMove 120s linear infinite;
          }
          .road-line-group {
            animation: waveMove 120s linear infinite;
          }
          .wave-group-1 {
            animation: waveFlow 20s ease-in-out infinite;
            transform-origin: center bottom;
          }
          .wave-group-2 {
            animation: waveFlow 24s ease-in-out infinite reverse;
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
            color: '#0f172a',
            marginTop: '-15vh',
            pointerEvents: 'auto',
          }}
        >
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

          <p
            style={{
              color: '#64748b',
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

