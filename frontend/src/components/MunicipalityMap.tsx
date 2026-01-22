import { useState, useEffect, useRef } from 'react'
import { useMunicipalityMap, type MunicipalityMapData } from '../hooks/useMunicipalityMap'
import { useTheme } from '../hooks/useTheme.tsx'
import { getColors, spacing, radii, shadows } from '../theme'

type Props = {
  onMunicipalitySelect: (safeName: string) => void
}

export function MunicipalityMap({ onMunicipalitySelect }: Props) {
  const { mapData, loading, error } = useMunicipalityMap()
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const [hoveredCode, setHoveredCode] = useState<number | null>(null)
  const [viewBox, setViewBox] = useState<string>('0 0 800 1000')
  const [zoom, setZoom] = useState(1)
  const [panX, setPanX] = useState(0)
  const [panY, setPanY] = useState(0)
  const [isDragging, setIsDragging] = useState(false)
  const [dragStart, setDragStart] = useState({ x: 0, y: 0 })
  const [hasDragged, setHasDragged] = useState(false)
  const svgRef = useRef<SVGSVGElement>(null)
  const containerRef = useRef<HTMLDivElement>(null)

  // Load viewBox from metadata
  useEffect(() => {
    fetch('/municipality_map_viewbox.json')
      .then((res) => res.json())
      .then((vb) => {
        if (vb && vb.x !== undefined && vb.y !== undefined && vb.width !== undefined && vb.height !== undefined) {
          setViewBox(`${vb.x} ${vb.y} ${vb.width} ${vb.height}`)
        }
      })
      .catch(() => {
        console.warn('Could not load viewBox metadata, using default')
      })
  }, [])

  // Zoom towards center of the visible area
  const handleZoom = (newZoom: number) => {
    if (!svgRef.current || !containerRef.current) return
    
    // Get the center of the container in screen coordinates
    const containerRect = containerRef.current.getBoundingClientRect()
    const screenCenterX = containerRect.left + containerRect.width / 2
    const screenCenterY = containerRect.top + containerRect.height / 2
    
    // Convert screen center to viewBox coordinates
    const pt = svgRef.current.createSVGPoint()
    pt.x = screenCenterX
    pt.y = screenCenterY
    const ctm = svgRef.current.getScreenCTM()
    if (!ctm) return
    const viewBoxCenter = pt.matrixTransform(ctm.inverse())
    
    // Find the content point currently at the viewBox center
    // Transform: translate(panX, panY) scale(zoom)
    // viewBoxCoord = (contentCoord + panX) * zoom
    // contentCoord = viewBoxCoord / zoom - panX
    const contentX = viewBoxCenter.x / zoom - panX
    const contentY = viewBoxCenter.y / zoom - panY
    
    // After zoom, keep the same content point at the viewBox center
    // viewBoxCoord = (contentCoord + newPanX) * newZoom
    // newPanX = viewBoxCoord / newZoom - contentCoord
    const newPanX = viewBoxCenter.x / newZoom - contentX
    const newPanY = viewBoxCenter.y / newZoom - contentY
    
    setZoom(newZoom)
    setPanX(newPanX)
    setPanY(newPanY)
  }

  const handleZoomIn = () => handleZoom(Math.min(zoom * 1.2, 3))
  const handleZoomOut = () => handleZoom(Math.max(zoom / 1.2, 0.5))
  const handleResetZoom = () => {
    setZoom(1)
    setPanX(0)
    setPanY(0)
  }

  // Simple drag - convert screen to SVG coordinates
  const getSVGPoint = (clientX: number, clientY: number) => {
    if (!svgRef.current) return { x: 0, y: 0 }
    const pt = svgRef.current.createSVGPoint()
    pt.x = clientX
    pt.y = clientY
    const ctm = svgRef.current.getScreenCTM()
    if (!ctm) return { x: 0, y: 0 }
    return pt.matrixTransform(ctm.inverse())
  }

  const handleMouseDown = (e: React.MouseEvent<SVGSVGElement>) => {
    if (e.button === 0) {
      e.preventDefault()
      setIsDragging(true)
      setHasDragged(false)
      const svgPoint = getSVGPoint(e.clientX, e.clientY)
      setDragStart({ x: svgPoint.x / zoom - panX, y: svgPoint.y / zoom - panY })
    }
  }

  useEffect(() => {
    if (!isDragging) return

    const handleMouseMove = (e: MouseEvent) => {
      e.preventDefault()
      if (!svgRef.current) return
      const svgPoint = getSVGPoint(e.clientX, e.clientY)
      const newPanX = svgPoint.x / zoom - dragStart.x
      const newPanY = svgPoint.y / zoom - dragStart.y
      
      if (Math.abs(newPanX - panX) > 1 || Math.abs(newPanY - panY) > 1) {
        setHasDragged(true)
      }

      setPanX(newPanX)
      setPanY(newPanY)
    }

    const handleMouseUp = () => {
      setIsDragging(false)
    }

    document.addEventListener('mousemove', handleMouseMove)
    document.addEventListener('mouseup', handleMouseUp)
    document.body.style.cursor = 'grabbing'
    document.body.style.userSelect = 'none'

    return () => {
      document.removeEventListener('mousemove', handleMouseMove)
      document.removeEventListener('mouseup', handleMouseUp)
      document.body.style.cursor = ''
      document.body.style.userSelect = ''
    }
  }, [isDragging, dragStart, zoom, panX, panY])

  // Simple touch drag
  const handleTouchStart = (e: React.TouchEvent<SVGSVGElement>) => {
    if (e.touches.length === 1) {
      e.preventDefault()
      setIsDragging(true)
      setHasDragged(false)
      const touch = e.touches[0]
      const svgPoint = getSVGPoint(touch.clientX, touch.clientY)
      setDragStart({ x: svgPoint.x / zoom - panX, y: svgPoint.y / zoom - panY })
    }
  }

  useEffect(() => {
    if (!isDragging) return

    const handleTouchMove = (e: TouchEvent) => {
      if (e.touches.length === 1) {
        e.preventDefault()
        if (!svgRef.current) return
        const touch = e.touches[0]
        const svgPoint = getSVGPoint(touch.clientX, touch.clientY)
        const newPanX = svgPoint.x / zoom - dragStart.x
        const newPanY = svgPoint.y / zoom - dragStart.y
        
        if (Math.abs(newPanX - panX) > 1 || Math.abs(newPanY - panY) > 1) {
          setHasDragged(true)
        }

        setPanX(newPanX)
        setPanY(newPanY)
      }
    }

    const handleTouchEnd = () => {
      setIsDragging(false)
    }

    document.addEventListener('touchmove', handleTouchMove, { passive: false })
    document.addEventListener('touchend', handleTouchEnd)

    return () => {
      document.removeEventListener('touchmove', handleTouchMove)
      document.removeEventListener('touchend', handleTouchEnd)
    }
  }, [isDragging, dragStart, zoom, panX, panY])

  if (loading) {
    return (
      <div
        style={{
          width: '100%',
          height: '100%',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          color: colors.textMuted,
          background: 'transparent',
        }}
      >
        Laddar karta...
      </div>
    )
  }

  if (error) {
    return (
      <div
        style={{
          width: '100%',
          height: '100%',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          color: colors.errorText,
          background: 'transparent',
        }}
      >
        Kunde inte ladda karta: {error}
      </div>
    )
  }

  const municipalitiesWithPaths = mapData.filter((m) => m.path)

  if (municipalitiesWithPaths.length === 0) {
    return (
      <div
        style={{
          width: '100%',
          height: '100%',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          color: colors.textMuted,
          textAlign: 'center',
          padding: spacing.xl,
          background: 'transparent',
        }}
      >
        <div>
          <p style={{ margin: '0 0 8px' }}>Kartdata är inte tillgänglig ännu.</p>
          <p style={{ margin: 0, fontSize: 14, opacity: 0.7 }}>
            Använd sökfunktionen ovan för att välja din kommun.
          </p>
        </div>
      </div>
    )
  }

  const handleMunicipalityClick = (municipality: MunicipalityMapData) => {
    if (hasDragged) return
    if (municipality.in_system && municipality.safe_name) {
      onMunicipalitySelect(municipality.safe_name)
    }
  }

  return (
    <div
      ref={containerRef}
      style={{
        width: '100%',
        height: '100%',
        position: 'relative',
        overflow: 'hidden',
      }}
    >
      {/* Zoom Controls */}
      <div
        style={{
          position: 'absolute',
          top: spacing.md,
          right: spacing.md,
          zIndex: 10,
          display: 'flex',
          flexDirection: 'column',
          gap: spacing.xs,
          background: themeMode === 'dark' 
            ? 'hsl(38 92% 53% / 0.5)' 
            : 'hsl(38 92% 53% / 0.15)',
          border: `1px solid ${colors.accentAmber}`,
          borderRadius: radii.m,
          padding: spacing.xs,
          boxShadow: shadows.softCardLight(themeMode),
        }}
      >
        <button
          onClick={handleZoomIn}
          style={{
            width: 32,
            height: 32,
            background: colors.surfaceElevated,
            border: 'none',
            borderRadius: radii.s,
            cursor: 'pointer',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontSize: 18,
            color: colors.textDefault,
            transition: 'all 0.2s',
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.background = colors.surfaceOverlay
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.background = colors.surfaceElevated
          }}
          title="Zoom in"
        >
          +
        </button>
        <button
          onClick={handleZoomOut}
          style={{
            width: 32,
            height: 32,
            background: colors.surfaceElevated,
            border: 'none',
            borderRadius: radii.s,
            cursor: 'pointer',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontSize: 18,
            color: colors.textDefault,
            transition: 'all 0.2s',
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.background = colors.surfaceOverlay
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.background = colors.surfaceElevated
          }}
          title="Zoom out"
        >
          −
        </button>
        <button
          onClick={handleResetZoom}
          style={{
            width: 32,
            height: 32,
            background: colors.surfaceElevated,
            border: 'none',
            borderRadius: radii.s,
            cursor: 'pointer',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontSize: 14,
            color: colors.textDefault,
            transition: 'all 0.2s',
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.background = colors.surfaceOverlay
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.background = colors.surfaceElevated
          }}
          title="Reset zoom"
        >
          ⌂
        </button>
      </div>

      <svg
        ref={svgRef}
        viewBox={viewBox}
        style={{
          width: '100%',
          height: '100%',
          cursor: isDragging ? 'grabbing' : 'grab',
          touchAction: 'none',
          background: 'transparent',
        }}
        preserveAspectRatio="xMidYMid meet"
        onMouseDown={handleMouseDown}
        onTouchStart={handleTouchStart}
      >
        <g transform={`translate(${panX}, ${panY}) scale(${zoom})`}>
          {municipalitiesWithPaths.map((municipality) => {
            const isHovered = hoveredCode === municipality.municipality_code
            const isInSystem = municipality.in_system
            const isClickable = isInSystem && municipality.safe_name

            return (
              <g key={municipality.municipality_code}>
                <title>
                  {municipality.proper_name
                    ? `${municipality.proper_name}${!isInSystem ? ' (ej tillgänglig)' : ''}`
                    : `Kommun ${municipality.municipality_code}`}
                </title>
                <path
                  d={municipality.path || ''}
                  fill={
                    isInSystem
                      ? isHovered
                        ? colors.accentAmber
                        : themeMode === 'dark'
                          ? `hsl(38 92% 53% / 0.5)`
                          : `hsl(38 92% 53% / 0.15)`
                      : colors.surfaceElevated
                  }
                  stroke={isInSystem ? colors.accentAmber : 'transparent'}
                  strokeWidth={isHovered ? 2.5 : 1.5}
                  opacity={isInSystem ? (isHovered ? 0.9 : 0.7) : 1}
                  cursor={isClickable ? 'pointer' : 'not-allowed'}
                  style={{
                    transition: 'all 0.2s ease',
                  }}
                  onClick={() => handleMunicipalityClick(municipality)}
                  onMouseEnter={() => {
                    if (isClickable) {
                      setHoveredCode(municipality.municipality_code)
                    }
                  }}
                  onMouseLeave={() => setHoveredCode(null)}
                />
              </g>
            )
          })}
        </g>
      </svg>
    </div>
  )
}
