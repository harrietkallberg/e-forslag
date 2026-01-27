import { useMemo } from 'react'

/**
 * Configuration for the pattern hook
 * @param fill - Color for the pattern paths (default: '#000000')
 * @param background - Background color (default: 'transparent')
 * @param rows - Number of rows of repeating units (default: 1)
 * @param columns - Number of columns of repeating units (default: 1)
 * @param opacity - Opacity for the background (default: 1)
 * @param scale - Scale factor for the entire pattern (maintains aspect ratio, e.g., 1.5 = 150% size) (default: 1)
 * @param ycutoff - If true, removes offset and cuts at the edge of the pattern vertically to show "half" patterns (default: false)
 * @param xcutoff - If true, removes offset and cuts at the edge of the pattern horizontally to show "half" patterns (default: false)
 */
type PatternConfig = {
  fill?: string
  background?: string
  rows?: number
  columns?: number
  opacity?: number
  scale?: number
  ycutoff?: boolean
  xcutoff?: boolean
}

type UsePatternResult = {
  PatternComponent: React.FC<React.SVGProps<SVGSVGElement>>
  patternSvg: string
}

// The shape itself starts with 'l0 0' which is relative, so we can use 'm0 0' to start at origin
// Path values rounded for simplicity
const BASE_PATH = 'm0 0l0 0c6.75 0 12.22 -5.47 12.22 -12.22l2.14 0l0 0c0 6.75 5.47 12.22 12.22 12.22l0 0l0 0c-6.75 0 -12.22 5.47 -12.22 12.22l-2.14 0c0 -6.75 -5.47 -12.22 -12.22 -12.22z'

// Dimensions of the base path (rounded path extends from -12.22 to +12.22)
// Total height is 24.44. We use 24.42 to ensure paths overlap slightly and eliminate gaps
// This accounts for any sub-pixel rendering or slight differences in the actual path bounds
const PATH_HEIGHT = 24.42

// X spacing between columns (from pattern analysis: ~41.77)
const X_SPACING = 41.77

// Y offset to ensure path is fully contained within background
// The path extends upward from its starting point, so we need to push it down
// Half of PATH_HEIGHT = 12.22 (exactly half to center the path)
const Y_OFFSET = 12.22 // Push down to account for the upward extension of the path

// Calculate X range of the path for xcutoff
// The path extends from x=0 to approximately x=26.58 (12.220459 + 2.1417236 + 12.220459)
// Middle x value = (end - start) / 2
const PATH_X_START = 0
const PATH_X_END = 12.220459 + 2.1417236 + 12.220459 // = 26.5826416
const PATH_X_MIDDLE = (PATH_X_END - PATH_X_START) / 2 // = 13.2913208
const X_OFFSET = PATH_X_MIDDLE // Offset to center the path for xcutoff

/**
 * Hook to generate a pattern using a repeating geometric shape
 * 
 * @param config - Configuration object for pattern customization
 * @returns Object with PatternComponent and patternSvg string
 * 
 * @example
 * ```tsx
 * // Basic usage with scale (maintains aspect ratio)
 * const { PatternComponent } = usePattern({
 *   fill: '#3b82f6',
 *   background: '#ffffff',
 *   rows: 2,
 *   columns: 1,
 *   scale: 2.0  // 200% size
 * })
 * 
 * return <PatternComponent />
 * 
 * // With ycutoff (shows middle portion vertically, removes offset)
 * const { PatternComponent: HalfPattern } = usePattern({
 *   fill: '#3b82f6',
 *   background: '#ffffff',
 *   rows: 2,
 *   columns: 1,
 *   scale: 1.5,
 *   ycutoff: true  // Removes offset and cuts at pattern edge vertically
 * })
 * 
 * // With xcutoff (shows middle portion horizontally, removes offset)
 * const { PatternComponent: HalfPatternX } = usePattern({
 *   fill: '#3b82f6',
 *   background: '#ffffff',
 *   rows: 2,
 *   columns: 2,
 *   scale: 1.5,
 *   xcutoff: true  // Removes offset and cuts at pattern edge horizontally
 * })
 * 
 * // With both cutoffs (shows middle portion in both directions)
 * const { PatternComponent: QuarterPattern } = usePattern({
 *   fill: '#3b82f6',
 *   background: '#ffffff',
 *   rows: 2,
 *   columns: 2,
 *   scale: 1.5,
 *   ycutoff: true,
 *   xcutoff: true
 * })
 * 
 * return <HalfPattern />
 * ```
 */
export function usePattern(config: PatternConfig = {}): UsePatternResult {
  const {
    fill = '#000000',
    background = 'transparent',
    rows = 1,
    columns = 1,
    opacity = 1,
    scale: configScale = 1,
    ycutoff = false,
    xcutoff = false,
  } = config

  // Calculate viewBox dimensions (shared logic for both PatternComponent and patternSvg)
  // Step 1: Pick as many items as specified (rows/columns)
  const fullViewBoxHeight = rows * PATH_HEIGHT
  const fullViewBoxWidth = columns * X_SPACING
  
  // Step 2: Apply cutoffs independently (after selecting items, before scaling)
  // xcutoff and ycutoff are independent - each can be enabled separately or together
  // xcutoff: removes X_OFFSET from left and right to show the middle portion horizontally
  // ycutoff: removes Y_OFFSET from top and bottom to show the middle portion vertically
  const viewBoxX = xcutoff ? X_OFFSET : 0
  const viewBoxY = ycutoff ? Y_OFFSET : 0
  const viewBoxWidth = xcutoff 
    ? (fullViewBoxWidth - (X_OFFSET * 2))  // Remove offset from both left and right
    : fullViewBoxWidth
  const viewBoxHeight = ycutoff 
    ? (fullViewBoxHeight - (Y_OFFSET * 2))  // Remove offset from both top and bottom
    : fullViewBoxHeight

  // Step 3: Scale to given factor (maintains aspect ratio)
  // Scaling is applied after cutoffs, so the final size is always correct
  const scaledWidth = viewBoxWidth * configScale
  const scaledHeight = viewBoxHeight * configScale

  const PatternComponent = useMemo(() => {
    return (props: React.SVGProps<SVGSVGElement>) => {
      // If width/height are provided via props, use them; otherwise use calculated scaled dimensions
      // This allows the viewBox to be independent of the display size
      const displayWidth = props.width ?? scaledWidth
      const displayHeight = props.height ?? scaledHeight
      
      return (
        <svg
          {...props}
          viewBox={`${viewBoxX} ${viewBoxY} ${viewBoxWidth} ${viewBoxHeight}`}
          width={displayWidth}
          height={displayHeight}
          fill="none"
          stroke="none"
          xmlns="http://www.w3.org/2000/svg"
          preserveAspectRatio="xMidYMid meet"
          style={{ overflow: 'hidden', ...props.style }}
        >
          {/* Background - positioned to match viewBox area */}
          <rect 
            x={viewBoxX}
            y={viewBoxY}
            width={viewBoxWidth} 
            height={viewBoxHeight} 
            fill={background} 
            fillOpacity={opacity}
          />
          {/* Render all specified items (rows/columns) */}
          {/* Paths are positioned to ensure edge-to-edge contact with no gaps */}
          {Array.from({ length: rows }).map((_, rowIndex) =>
            Array.from({ length: columns }).map((_, colIndex) => (
              <g
                key={`${rowIndex}-${colIndex}`}
                transform={`translate(${colIndex * X_SPACING}, ${rowIndex * PATH_HEIGHT + Y_OFFSET})`}
              >
                <path fill={fill} stroke="none" d={BASE_PATH} fillRule="evenodd" />
              </g>
            ))
          )}
        </svg>
      )
    }
  }, [fill, background, rows, columns, opacity, configScale, ycutoff, xcutoff, viewBoxX, viewBoxY, viewBoxWidth, viewBoxHeight, scaledWidth, scaledHeight, fullViewBoxWidth, fullViewBoxHeight])

  const patternSvg = useMemo(() => {

    // Render all specified items (rows/columns)
    const paths = Array.from({ length: rows })
      .map((_, rowIndex) =>
        Array.from({ length: columns })
          .map((_, colIndex) => {
            const x = colIndex * X_SPACING
            const y = rowIndex * PATH_HEIGHT + Y_OFFSET
            return `<g transform="translate(${x}, ${y})"><path fill="${fill}" stroke="none" d="${BASE_PATH}" fill-rule="evenodd"/></g>`
          })
          .join('')
      )
      .join('')

    return `
      <svg version="1.1" viewBox="${viewBoxX} ${viewBoxY} ${viewBoxWidth} ${viewBoxHeight}" width="${scaledWidth}" height="${scaledHeight}" fill="none" stroke="none" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="xMidYMid meet" style="overflow: hidden;">
        <rect x="${viewBoxX}" y="${viewBoxY}" width="${viewBoxWidth}" height="${viewBoxHeight}" fill="${background}" fill-opacity="${opacity}"/>
        ${paths}
      </svg>
    `
  }, [fill, background, rows, columns, opacity, ycutoff, xcutoff, configScale, viewBoxX, viewBoxY, viewBoxWidth, viewBoxHeight, scaledWidth, scaledHeight, fullViewBoxWidth, fullViewBoxHeight])

  return {
    PatternComponent,
    patternSvg,
  }
}
