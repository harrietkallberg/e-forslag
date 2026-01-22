import { useState, useRef, useEffect, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMunicipalityMap, type MunicipalityMapData } from '../hooks/useMunicipalityMap'
import { useMunicipality } from '../contexts/MunicipalityContext'
import { MunicipalityMap } from '../components/MunicipalityMap'
import { useTheme } from '../hooks/useTheme'
import { usePattern } from '../hooks/usePattern'
import { backgrounds, getColors, radii, shadows, spacing, typography } from '../theme'
import { getMunicipalityDisplayNameFromMap } from '../lib/municipalityNames'

function getMunicipalityDisplayName(code: string, inSystemData: MunicipalityMapData[]): string {
  return getMunicipalityDisplayNameFromMap(code, inSystemData)
}

export default function Landing() {
  const navigate = useNavigate()
  const { themeMode, setThemeMode } = useTheme()
  const colors = getColors(themeMode)
  const { inSystemData, loading } = useMunicipalityMap()
  const { setMunicipality } = useMunicipality()

  const { PatternComponent: MapPatternComponent } = usePattern({
    fill: colors.backgroundSoft,
    background: colors.accentAmber,
    rows: 2,
    columns: 1,
    opacity: 1, 
    scale: 27.0,
    ycutoff: true,
    xcutoff: true,
  })

  const municipalities = useMemo(() => {
    return inSystemData
      .map((m) => m.safe_name)
      .filter((name): name is string => name !== null)
  }, [inSystemData])

  const toggleTheme = () => setThemeMode(themeMode === 'light' ? 'dark' : 'light')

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
      return
    }
    const query = searchQuery.toLowerCase().trim()
    const filtered = municipalities.filter((m) => {
      const display = getMunicipalityDisplayName(m, inSystemData).toLowerCase()
      return m.toLowerCase().includes(query) || display.includes(query)
    })
    setFilteredMunicipalities(filtered)
    setShowDropdown(filtered.length > 0)
  }, [searchQuery, municipalities, inSystemData])

  const handleMunicipalitySelect = (municipality: string) => {
    const result = setMunicipality(municipality, inSystemData)
    if (!result.success) {
      setErrorMessage(result.error || 'Kommunen finns inte i systemet')
      setShowNotFound(true)
      return
    }
    navigate('/forslag')
  }

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!searchQuery.trim()) return
    const query = searchQuery.toLowerCase().trim()
    const found = municipalities.find(m => 
      m.toLowerCase() === query || 
      getMunicipalityDisplayName(m, inSystemData).toLowerCase() === query
    )
    if (found) handleMunicipalitySelect(found)
    else setShowNotFound(true)
  }

  return (
    <>
      {/* Background Layer */}
      <div style={{ position: 'fixed', inset: 0, background: backgrounds.landing(themeMode), zIndex: 0, pointerEvents: 'none' }} />

      {/* Theme Toggle */}
      <button
        onClick={toggleTheme}
        style={{
          position: 'fixed', top: spacing.lg, left: spacing.lg, zIndex: 100,
          width: 50, height: 28, borderRadius: 14, border: `1px solid ${colors.accentAmber}`,
          background: themeMode === 'dark' ? 'hsl(38 92% 53% / 0.5)' : 'hsl(38 92% 53% / 0.15)',
          backdropFilter: 'blur(20px)', cursor: 'pointer', display: 'flex', alignItems: 'center', padding: 2
        }}
      >
        <div style={{
          width: 24, height: 24, borderRadius: '50%', background: colors.surfaceElevated,
          transform: themeMode === 'light' ? 'translateX(0)' : 'translateX(22px)',
          transition: 'transform 0.3s ease', display: 'flex', alignItems: 'center', justifyContent: 'center'
        }}>
          {themeMode === 'light' ? '☀' : '🌙'}
        </div>
      </button>

      {/* Main Wrapper: Shifted up via paddingTop */}
      <div style={{ 
        position: 'relative', 
        zIndex: 1, 
        minHeight: '100vh', 
        display: 'flex', 
        justifyContent: 'center', 
        padding: '20px 5% 40px 10%' // Reduced top padding from 120px to 60px
      }}>
        {/* Flex Container: alignItems: 'center' aligns both columns by their middle line */}
        <div style={{ 
          width: '100%', 
          display: 'flex', 
          gap: 270, 
          flexWrap: 'wrap',
          alignItems: 'center', // This is the horizontal middle-line alignment
          justifyContent: 'space-between'
        }}>
          
          {/* Left Column: Search & Text */}
          <div style={{ flex: '1 1 500px', maxWidth: 550 }}>
            <h1 style={{ fontSize: typography.h1.size, color: colors.textDefault, marginBottom: spacing.lg }}>
              Sök efter din hemkommun och se vad dina grannar föreslår!
            </h1>
            <form onSubmit={handleSearchSubmit} style={{ position: 'relative' }}>
              <input
                ref={searchInputRef}
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Sök efter din kommun..."
                style={{
                  width: '100%', padding: '16px 20px', fontSize: 18,
                  background: colors.surfaceElevated, color: colors.textDefault,
                  border: `2px solid ${colors.borderSoft}`, borderRadius: radii.l,
                }}
              />
              {showDropdown && filteredMunicipalities.length > 0 && (
                <div ref={dropdownRef} style={{ position: 'absolute', top: '100%', left: 0, right: 0, background: colors.surfaceElevated, zIndex: 1000, borderRadius: radii.l, marginTop: 8, border: `1px solid ${colors.borderSoft}`, maxHeight: 300, overflow: 'auto' }}>
                  {filteredMunicipalities.map(m => (
                    <button key={m} type="button" onClick={() => handleMunicipalitySelect(m)} style={{ width: '100%', padding: 12, textAlign: 'left', background: 'transparent', border: 'none', color: colors.textDefault, cursor: 'pointer' }}>
                      {getMunicipalityDisplayName(m, inSystemData)}
                    </button>
                  ))}
                </div>
              )}
            </form>
          </div>

          {/* Right Column: THE FRAME STACK */}
          <div
            style={{
              flex: 1,
              height: 660,
              position: 'relative',
              flexShrink: 0,
              background: colors.backgroundSoft,
              overflow: 'hidden'
            }}
          >
            {/* Layer 1: The Pattern Frame (Bottom) */}
            <div style={{ position: 'absolute', inset: '0px 0px 50px 0px', zIndex: 1, pointerEvents: 'none', opacity: 0.3 }}>
              <MapPatternComponent />
            </div>

            {/* Layer 2: The Interactive Map (On Top) */}
            <div style={{ 
              position: 'absolute',
              inset: '0px 0px 40px 70px', 
              zIndex: 2, 
              display: 'flex', 
              alignItems: 'center', // Centered within its inset area
              justifyContent: 'center'
            }}>
              <MunicipalityMap onMunicipalitySelect={handleMunicipalitySelect} />
            </div>
          </div>

        </div>
      </div>
    </>
  )
}
