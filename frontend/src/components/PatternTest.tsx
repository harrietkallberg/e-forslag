import { usePattern } from '../hooks/usePattern'
import { useTheme } from '../hooks/useTheme'
import { getColors } from '../theme'

export function PatternTest() {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)

  const { PatternComponent: Pattern21 } = usePattern({
    fill: colors.accentAmber,
    background: colors.surfaceElevated,
    rows: 2,
    columns: 1,
    opacity: 1,
    scale: 8.0,
  })

  const { PatternComponent: Pattern33 } = usePattern({
    fill: '#3b82f6',
    background: '#ffffff',
    rows: 3,
    columns: 3,
    opacity: 1,
    scale: 5.0,
  })

  const { PatternComponent: Pattern11 } = usePattern({
    fill: '#22c55e',
    background: '#f0f0f0',
    rows: 1,
    columns: 1,
    opacity: 1,
    scale: 4.0,
  })

  // Patterns with ycutoff enabled
  const { PatternComponent: Pattern21Cutoff } = usePattern({
    fill: colors.accentAmber,
    background: colors.surfaceElevated,
    rows: 2,
    columns: 1,
    opacity: 1,
    scale: 8.0,
    ycutoff: true,
  })

  const { PatternComponent: Pattern33Cutoff } = usePattern({
    fill: '#3b82f6',
    background: '#ffffff',
    rows: 3,
    columns: 3,
    opacity: 1,
    scale: 5.0,
    ycutoff: true,
  })

  const { PatternComponent: Pattern11Cutoff } = usePattern({
    fill: '#22c55e',
    background: '#f0f0f0',
    rows: 1,
    columns: 1,
    opacity: 1,
    scale: 4.0,
    ycutoff: true,
  })

  // Patterns using scale factor (maintains aspect ratio)
  const { PatternComponent: Pattern21Scale } = usePattern({
    fill: '#ef4444',
    background: '#ffffff',
    rows: 2,
    columns: 1,
    opacity: 1,
    scale: 1.5, // 150% size
  })

  const { PatternComponent: Pattern33Scale } = usePattern({
    fill: '#8b5cf6',
    background: '#f0f0f0',
    rows: 3,
    columns: 3,
    opacity: 1,
    scale: 0.8, // 80% size
  })

  const { PatternComponent: Pattern21ScaleCutoff } = usePattern({
    fill: '#ef4444',
    background: '#ffffff',
    rows: 2,
    columns: 1,
    opacity: 1,
    scale: 2.0, // 200% size
    ycutoff: true,
    xcutoff : true,
  })

  // Patterns with xcutoff enabled
  const { PatternComponent: Pattern22XCutoff } = usePattern({
    fill: '#10b981',
    background: '#ffffff',
    rows: 2,
    columns: 2,
    opacity: 1,
    scale: 6.0,
    xcutoff: true,
  })

  const { PatternComponent: Pattern22BothCutoff } = usePattern({
    fill: '#f59e0b',
    background: '#ffffff',
    rows: 2,
    columns: 2,
    opacity: 1,
    scale: 6.0,
    ycutoff: true,
    xcutoff: true,
  })

  return (
    <div style={{ padding: '40px', display: 'flex', flexDirection: 'column', gap: '40px' }}>
      <h2>Pattern Hook Test</h2>
      
      <div style={{ background: '#e0f2fe', padding: '20px', borderRadius: '8px', border: '2px solid #0284c7' }}>
        <h3 style={{ marginTop: 0 }}>📐 Pattern Generation Order</h3>
        <ol style={{ margin: '8px 0', paddingLeft: '20px' }}>
          <li><strong>Pick items:</strong> Select the specified number of rows and columns</li>
          <li><strong>Apply cutoff:</strong> If ycutoff/xcutoff is true, remove offset and cut at pattern edge (vertically/horizontally)</li>
          <li><strong>Apply scale:</strong> Scale the final pattern to the given factor (maintains aspect ratio)</li>
        </ol>
        <p style={{ margin: '8px 0', marginTop: '12px' }}>
          <strong>Scale:</strong> Example: scale: 8.0 = 800% size. The scale is applied after cutoff, so the final size is always correct.
        </p>
      </div>
      
      <div>
        <h3>Pattern 2x1 (2 rows, 1 column) - Full pattern</h3>
        <div style={{ border: '2px solid #ccc', padding: '20px', background: '#f9f9f9' }}>
          <Pattern21 />
        </div>
      </div>

      <div>
        <h3>Pattern 2x1 (2 rows, 1 column) - With ycutoff (half pattern)</h3>
        <div style={{ border: '2px solid #ccc', padding: '20px', background: '#f9f9f9' }}>
          <Pattern21Cutoff />
        </div>
      </div>

      <div>
        <h3>Pattern 3x3 (3 rows, 3 columns) - Full pattern</h3>
        <div style={{ border: '2px solid #ccc', padding: '20px', background: '#f9f9f9' }}>
          <Pattern33 />
        </div>
      </div>

      <div>
        <h3>Pattern 3x3 (3 rows, 3 columns) - With ycutoff (half pattern)</h3>
        <div style={{ border: '2px solid #ccc', padding: '20px', background: '#f9f9f9' }}>
          <Pattern33Cutoff />
        </div>
      </div>

      <div>
        <h3>Pattern 1x1 (single shape) - Full pattern</h3>
        <div style={{ border: '2px solid #ccc', padding: '20px', background: '#f9f9f9' }}>
          <Pattern11 />
        </div>
      </div>

      <div>
        <h3>Pattern 1x1 (single shape) - With ycutoff (half pattern)</h3>
        <div style={{ border: '2px solid #ccc', padding: '20px', background: '#f9f9f9' }}>
          <Pattern11Cutoff />
        </div>
      </div>

      <div>
        <h3>Pattern 2x1 - Using scale: 1.5 (150% size, maintains aspect ratio)</h3>
        <div style={{ border: '2px solid #ccc', padding: '20px', background: '#f9f9f9' }}>
          <Pattern21Scale />
        </div>
      </div>

      <div>
        <h3>Pattern 3x3 - Using scale: 0.8 (80% size, maintains aspect ratio)</h3>
        <div style={{ border: '2px solid #ccc', padding: '20px', background: '#f9f9f9' }}>
          <Pattern33Scale />
        </div>
      </div>

      <div>
        <h3>Pattern 2x1 - Using scale: 2.0 with ycutoff (200% size, half pattern vertically)</h3>
        <div style={{ border: '2px solid #ccc', padding: '20px', background: '#f9f9f9' }}>
          <Pattern21ScaleCutoff />
        </div>
      </div>

      <div>
        <h3>Pattern 2x2 - Using scale: 6.0 with xcutoff (half pattern horizontally)</h3>
        <div style={{ border: '2px solid #ccc', padding: '20px', background: '#f9f9f9' }}>
          <Pattern22XCutoff />
        </div>
      </div>

      <div>
        <h3>Pattern 2x2 - Using scale: 6.0 with both ycutoff and xcutoff (quarter pattern)</h3>
        <div style={{ border: '2px solid #ccc', padding: '20px', background: '#f9f9f9' }}>
          <Pattern22BothCutoff />
        </div>
      </div>

      <div>
        <h3>Debug Info</h3>
        <pre style={{ background: '#f0f0f0', padding: '10px', fontSize: '12px' }}>
          {JSON.stringify({
            themeMode,
            accentAmber: colors.accentAmber,
            surfaceElevated: colors.surfaceElevated,
          }, null, 2)}
        </pre>
      </div>
    </div>
  )
}

