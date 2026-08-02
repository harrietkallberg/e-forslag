import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMunicipality } from '../contexts/MunicipalityContext'
import { useMunicipalityMap } from '../hooks/useMunicipalityMap'
import { useTheme } from '../hooks/useTheme.tsx'
import { recordEfterfraganIfNeeded } from '../lib/recordEfterfraganIfNeeded'
import { getColors, radii, spacing } from '../theme'
import type { MunicipalityMapData } from '../types'

export function HemkommunSwitcher() {
  const navigate = useNavigate()
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const { hemkommunName, setHemkommun } = useMunicipality()
  const { mapData } = useMunicipalityMap()
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')

  const matches = useMemo(() => {
    if (!query.trim()) return []
    return mapData.filter((m) =>
      m.proper_name.toLowerCase().includes(query.toLowerCase()),
    )
  }, [query, mapData])

  const select = (m: MunicipalityMapData) => {
    setHemkommun(m.safe_name, m.proper_name)
    recordEfterfraganIfNeeded(m)
    setOpen(false)
    setQuery('')
    navigate(`/forslag/${m.safe_name}`)
  }

  return (
    <div style={{ position: 'relative' }}>
      {open ? (
        <div>
          <input
            type="text"
            placeholder="Sök kommun…"
            value={query}
            autoFocus
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Sök kommun"
            style={{
              width: 180,
              padding: `${spacing.sm}px ${spacing.md}px`,
              borderRadius: radii.l,
              border: `1px solid ${colors.borderGlass}`,
              background: colors.surfaceElevated,
              color: colors.textDefault,
              fontSize: 14,
            }}
          />
          {matches.length > 0 && (
            <div
              style={{
                position: 'absolute',
                top: '100%',
                left: 0,
                right: 0,
                marginTop: 4,
                background: colors.surfaceElevated,
                border: `1px solid ${colors.borderGlass}`,
                borderRadius: radii.l,
                zIndex: 100,
                maxHeight: 220,
                overflowY: 'auto',
              }}
            >
              {matches.map((m) => (
                <button
                  key={m.municipality_code}
                  type="button"
                  onClick={() => select(m)}
                  style={{
                    display: 'block',
                    width: '100%',
                    textAlign: 'left',
                    border: 'none',
                    background: 'transparent',
                    padding: `${spacing.sm}px ${spacing.md}px`,
                    cursor: 'pointer',
                    color: colors.textDefault,
                    fontSize: 14,
                  }}
                >
                  {m.proper_name}
                </button>
              ))}
            </div>
          )}
        </div>
      ) : (
        <button
          type="button"
          onClick={() => setOpen(true)}
          aria-label={hemkommunName ? `Byt Hemkommun (${hemkommunName})` : 'Byt Hemkommun'}
          style={{
            border: `1px solid ${colors.borderGlass}`,
            background: colors.surfaceOverlay,
            color: colors.textDefault,
            borderRadius: radii.xl,
            padding: `${spacing.sm}px ${spacing.lg}px`,
            cursor: 'pointer',
            fontSize: 14,
            fontWeight: 600,
          }}
        >
          {hemkommunName || 'Välj Hemkommun'}
        </button>
      )}
    </div>
  )
}
