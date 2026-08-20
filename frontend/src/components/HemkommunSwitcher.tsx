import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useMunicipality } from '../contexts/MunicipalityContext'
import { useMunicipalityMap } from '../hooks/useMunicipalityMap'
import { recordEfterfraganIfNeeded } from '../lib/recordEfterfraganIfNeeded'
import { canonicalMunicipalitySafeName } from '../lib/municipalitySafeName'
import { brand } from '../theme'
import type { MunicipalityMapData } from '../types'

const PILL_WIDTH = 400
const MAX_MATCHES = 5

export function HemkommunSwitcher() {
  const navigate = useNavigate()
  const location = useLocation()
  const { hemkommun, hemkommunName, setHemkommun } = useMunicipality()
  const { mapData } = useMunicipalityMap()
  const [searching, setSearching] = useState(false)
  const [query, setQuery] = useState('')
  const rootRef = useRef<HTMLDivElement>(null)

  const onHelaSverige = location.pathname.startsWith('/utforska')
  const onKommunsida = location.pathname.startsWith('/forslag/')
  const hemkommunActive = onKommunsida || (!onHelaSverige && Boolean(hemkommun))

  const matches = useMemo(() => {
    if (!query.trim()) return []
    return mapData
      .filter((m) => m.proper_name.toLowerCase().includes(query.toLowerCase()))
      .slice(0, MAX_MATCHES)
  }, [query, mapData])

  const select = (m: MunicipalityMapData) => {
    const safeName = canonicalMunicipalitySafeName(m.safe_name)
    setHemkommun(safeName, m.proper_name)
    recordEfterfraganIfNeeded({ ...m, safe_name: safeName })
    setSearching(false)
    setQuery('')
    navigate(`/forslag/${safeName}`)
  }

  const goHemkommun = () => {
    if (searching) return
    if (hemkommun) {
      navigate(`/forslag/${hemkommun}`)
      return
    }
    setSearching(true)
  }

  useEffect(() => {
    if (!searching) return
    const onPointerDown = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setSearching(false)
        setQuery('')
      }
    }
    document.addEventListener('mousedown', onPointerDown)
    return () => document.removeEventListener('mousedown', onPointerDown)
  }, [searching])

  const segmentBase: React.CSSProperties = {
    flex: 1,
    minWidth: 0,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    borderRadius: 18,
    padding: '7px 12px',
    fontWeight: 600,
    fontSize: 14,
    boxSizing: 'border-box',
    cursor: 'pointer',
    border: 'none',
    textDecoration: 'none',
    fontFamily: brand.font,
  }

  const activeSegment: React.CSSProperties = {
    ...segmentBase,
    background: 'rgb(112, 12, 57)',
    color: '#fff',
  }

  const inactiveSegment: React.CSSProperties = {
    ...segmentBase,
    background: 'transparent',
    color: 'rgb(112, 12, 57)',
    opacity: 0.7,
  }

  return (
    <div ref={rootRef} style={{ position: 'relative', width: PILL_WIDTH }}>
      <div
        style={{
          display: 'flex',
          background: brand.surface,
          border: '1px solid #E4D5DC',
          borderRadius: 22,
          padding: 4,
          width: '100%',
          boxSizing: 'border-box',
        }}
      >
        <div style={{ flex: 1, minWidth: 0 }}>
          {searching ? (
            <div style={{ ...activeSegment, justifyContent: 'flex-start' }}>
              <span aria-hidden style={{ fontSize: 14 }}>
                ⌕
              </span>
              <input
                type="text"
                placeholder="Sök kommun…"
                value={query}
                autoFocus
                onChange={(e) => setQuery(e.target.value)}
                aria-label="Sök kommun"
                className="kommun-search-input"
                style={{
                  border: 'none',
                  outline: 'none',
                  fontSize: 14,
                  fontWeight: 600,
                  color: '#fff',
                  flex: 1,
                  background: 'transparent',
                  minWidth: 0,
                  width: 0,
                  fontFamily: brand.font,
                }}
              />
            </div>
          ) : (
            <div
              style={{
                ...(hemkommunActive ? activeSegment : inactiveSegment),
                padding: 0,
                gap: 0,
              }}
            >
              <button
                type="button"
                onClick={goHemkommun}
                aria-label={
                  hemkommunName
                    ? `Gå till Hemkommun (${hemkommunName})`
                    : 'Välj Hemkommun'
                }
                style={{
                  ...segmentBase,
                  flex: 1,
                  background: 'transparent',
                  color: 'inherit',
                  opacity: 1,
                  justifyContent: 'flex-end',
                  paddingRight: 4,
                  borderRadius: '18px 0 0 18px',
                }}
              >
                <span
                  style={{
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                    whiteSpace: 'nowrap',
                  }}
                >
                  {hemkommunName || 'Välj Hemkommun'}
                </span>
              </button>
              <button
                type="button"
                aria-label={
                  hemkommunName
                    ? `Byt Hemkommun (${hemkommunName})`
                    : 'Byt Hemkommun'
                }
                onClick={() => setSearching(true)}
                style={{
                  border: 'none',
                  background: 'transparent',
                  color: 'inherit',
                  padding: '7px 12px 7px 4px',
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  opacity: 0.85,
                  flex: 'none',
                  borderRadius: '0 18px 18px 0',
                }}
              >
                <PencilIcon />
              </button>
            </div>
          )}
        </div>
        <Link
          to="/utforska"
          style={onHelaSverige ? activeSegment : inactiveSegment}
        >
          Hela Sverige
        </Link>
      </div>

      {searching && matches.length > 0 ? (
        <div
          style={{
            position: 'absolute',
            top: 'calc(100% + 8px)',
            left: 0,
            right: 0,
            background: brand.surface,
            border: `1px solid ${brand.border}`,
            borderRadius: 14,
            boxShadow: '0 8px 24px rgba(0,0,0,.1)',
            padding: 8,
            zIndex: 100,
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
                padding: '9px 12px',
                borderRadius: 10,
                cursor: 'pointer',
                color: brand.text,
                fontSize: 13.5,
                fontFamily: brand.font,
              }}
            >
              {m.proper_name}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  )
}

function PencilIcon() {
  return (
    <svg
      width="14"
      height="14"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      <path d="M11 4H7a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-4" />
      <path d="M18.5 2.5a2.12 2.12 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" />
    </svg>
  )
}
