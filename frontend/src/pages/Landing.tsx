// src/pages/Landing.tsx
import { useState, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMunicipalityMap } from '../hooks/useMunicipalityMap'
import { useMunicipality } from '../contexts/MunicipalityContext'
import { MunicipalityMap } from '../components/MunicipalityMap'
import { useTheme } from '../hooks/useTheme'
import { getColors, radii, spacing } from '../theme'
import type { MunicipalityMapData } from '../types'

export default function Landing() {
  const navigate = useNavigate()
  const { themeMode, setThemeMode } = useTheme()
  const colors = getColors(themeMode)
  
  const { inSystemData, loading, error } = useMunicipalityMap()
  const { setMunicipality } = useMunicipality() 

  const [searchQuery, setSearchQuery] = useState('')
  const [showDropdown, setShowDropdown] = useState(false)

  const toggleTheme = () => setThemeMode(themeMode === 'light' ? 'dark' : 'light')

  const filteredResults = useMemo(() => {
    if (!searchQuery.trim()) return []
    return inSystemData.filter((m) =>
      m.proper_name.toLowerCase().includes(searchQuery.toLowerCase())
    )
  }, [searchQuery, inSystemData])

  const handleSelect = (m: MunicipalityMapData) => {
    // MUST update context so TopNav sees the change
    setMunicipality(m.safe_name, m.proper_name)
    // Navigate using the safe_name identifier
    navigate(`/forslag/${m.safe_name}`)
  }

  return (
    <div style={{ 
      minHeight: '100vh', 
      background: colors.surfaceBase, 
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      padding: spacing.xl,
      position: 'relative',
      overflow: 'hidden' // Prevents large map coordinates from causing scrollbars
    }}>
      
      {/* Theme Toggle */}
      <button
        onClick={toggleTheme}
        style={{
          position: 'absolute', top: spacing.lg, left: spacing.lg, zIndex: 100,
          width: 50, height: 28, borderRadius: 14, border: `1px solid ${colors.accentAmber}`,
          background: themeMode === 'dark' ? 'hsl(38 92% 53% / 0.5)' : 'hsl(38 92% 53% / 0.15)',
          cursor: 'pointer', display: 'flex', alignItems: 'center', padding: '2px',
        }}
      >
        <div style={{
          width: 24, height: 24, borderRadius: '50%', background: colors.surfaceElevated,
          transform: themeMode === 'light' ? 'translateX(0)' : 'translateX(22px)',
          transition: 'transform 0.3s cubic-bezier(0.4, 0, 0.2, 1)',
          display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 12
        }}>
          {themeMode === 'light' ? '☀️' : '🌙'}
        </div>
      </button>

      <div style={{ 
        display: 'flex', width: '100%', maxWidth: 1200, gap: 60, alignItems: 'center', zIndex: 1
      }}>
        
        {/* Left Column: Text & Search */}
        <div style={{ flex: 1, maxWidth: 500 }}>
          <h1 style={{ fontSize: 56, fontWeight: 800, marginBottom: 24, color: colors.textDefault }}>
            Din röst i din kommun.
          </h1>
          
          <div style={{ position: 'relative' }}>
            <input
              type="text"
              placeholder="Sök efter din kommun..."
              value={searchQuery}
              onChange={(e) => { setSearchQuery(e.target.value); setShowDropdown(true); }}
              style={{
                width: '100%', padding: '16px 20px', borderRadius: radii.l,
                border: `1px solid ${colors.borderSoft}`, background: colors.surfaceBase,
                color: colors.textDefault, outline: 'none'
              }}
            />
            {showDropdown && filteredResults.length > 0 && (
              <div style={{
                position: 'absolute', top: '100%', left: 0, right: 0,
                marginTop: 8, background: colors.surfaceBase, borderRadius: radii.l,
                border: `1px solid ${colors.borderSoft}`, maxHeight: 300, overflowY: 'auto', zIndex: 20
              }}>
                {filteredResults.map((m) => (
                  <button
                    key={m.municipality_code}
                    onClick={() => handleSelect(m)}
                    style={{
                      width: '100%', padding: '12px 20px', textAlign: 'left',
                      background: 'transparent', border: 'none', color: colors.textDefault,
                      cursor: 'pointer', borderBottom: `1px solid ${colors.borderSoft}`
                    }}
                  >
                    {m.proper_name}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right Column: D-SHAPE FRAME */}
        <div style={{ 
          flex: 1.2, height: 660, position: 'relative',
          background: 'hsl(329, 94%, 23%)', borderRadius: '330px 0 0 330px',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          overflow: 'hidden' // Keeps the large SVG contained
        }}>
          {loading ? (
            <p style={{ color: '#fff' }}>Hämtar karta...</p>
          ) : error ? (
            <p style={{ color: '#fff', padding: 20, textAlign: 'center', maxWidth: 360 }}>
              Kunde inte visa kartan: {error}
              {error?.toLowerCase().includes('fetch') && (
                <span style={{ display: 'block', marginTop: 12, fontSize: 14, opacity: 0.9 }}>
                  Kontrollera att backend-API:et körs (t.ex. npm run dev i backend-mappen).
                </span>
              )}
            </p>
          ) : (
            <div style={{ width: '90%', height: '90%', marginLeft: '5%' }}>
              <MunicipalityMap 
                onMunicipalitySelect={(safeName) => {
                  const match = inSystemData.find(d => d.safe_name === safeName)
                  if (match) handleSelect(match)
                }} 
              />
            </div>
          )}
        </div>
      </div>
    </div>
  )
}