import { useState, useMemo } from 'react'
import { createPortal } from 'react-dom'
import { useMunicipalityMap } from '../hooks/useMunicipalityMap'
import { useTheme } from '../hooks/useTheme.tsx'
import { getColors } from '../theme'

type Props = {
  onMunicipalitySelect: (safeName: string) => void
}

export function MunicipalityMap({ onMunicipalitySelect }: Props) {
  const { mapData, loading, error } = useMunicipalityMap()
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  
  // State for hover and tooltip positioning
  const [hoveredMuni, setHoveredMuni] = useState<{ code: number; name: string } | null>(null)
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 })

  const dynamicViewBox = useMemo(() => {
    if (!mapData || mapData.length === 0) return "0 0 800 1000";
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;

    mapData.forEach(m => {
      if (!m.path) return;
      const nums = m.path.match(/-?\d+(\.\d+)?/g);
      if (nums) {
        for (let i = 0; i < nums.length; i += 2) {
          const x = parseFloat(nums[i]);
          const y = parseFloat(nums[i + 1]);
          if (x < minX) minX = x;
          if (y < minY) minY = y;
          if (x > maxX) maxX = x;
          if (y > maxY) maxY = y;
        }
      }
    });

    const width = maxX - minX;
    const height = maxY - minY;
    const padding = Math.max(width, height) * 0.01;
    return `${minX - padding} ${minY - padding} ${width + padding * 2} ${height + padding * 2}`;
  }, [mapData]);

  // Update mouse position for the floating label
  const handleMouseMove = (e: React.MouseEvent) => {
    setMousePos({ x: e.clientX, y: e.clientY })
  }

  if (loading) return <div style={{ color: colors.textMuted }}>Hämtar karta...</div>;
  if (error) return <div style={{ color: colors.errorText }}>{error}</div>;

  return (
    <div 
      onMouseMove={handleMouseMove}
      style={{ width: '100%', height: '100%', position: 'relative' }}
    >
      <svg
        viewBox={dynamicViewBox}
        style={{
          width: '100%',
          height: '100%',
          transform: 'scale(1, -1)' 
        }}
        preserveAspectRatio="xMidYMid meet"
      >
        <g>
          {mapData.map((municipality) => {
            const isHovered = hoveredMuni?.code === municipality.municipality_code;
            const isInSystem = municipality.in_system;

            return (
              <path
                key={municipality.municipality_code}
                d={municipality.path || ''}
                fill={
                  isInSystem
                    ? isHovered
                      ? colors.accentAmber
                      : 'hsl(333 81% 32% / 1)'
                    : 'hsl(333 81% 14% / 1)'
                }
                stroke={ 'hsl(337 70% 16%)' }
                strokeWidth={dynamicViewBox.includes('6000000') ? 1200 : 6}
                style={{ cursor: isInSystem ? 'pointer' : 'default', transition: 'all 0.2s' }}
                onClick={() => isInSystem && onMunicipalitySelect(municipality.safe_name)}
                onMouseEnter={() => {
                  if (isInSystem) {
                    setHoveredMuni({ 
                      code: municipality.municipality_code, 
                      name: municipality.proper_name 
                    })
                  }
                }}
                onMouseLeave={() => setHoveredMuni(null)}
              />
            );
          })}
        </g>
      </svg>

      {/* Floating Tooltip Label — portaled so overflow/transform parents don't clip it */}
      {hoveredMuni &&
        createPortal(
          <div
            style={{
              position: 'fixed',
              top: mousePos.y - 45,
              left: mousePos.x + 15,
              pointerEvents: 'none',
              backgroundColor: colors.surfaceElevated,
              color: colors.textDefault,
              padding: '6px 12px',
              borderRadius: '8px',
              border: `1px solid ${colors.accentAmber}`,
              boxShadow: '0 4px 12px hsl(0 0% 0% / 0.15)',
              zIndex: 10000,
              fontSize: '14px',
              fontWeight: 600,
              whiteSpace: 'nowrap',
              backdropFilter: 'blur(4px)',
            }}
          >
            {hoveredMuni.name}
          </div>,
          document.body
        )}
    </div>
  );
}