import type { ThemeMode } from './hooks/useTheme.tsx'

const toHsl = (h: number, s: number, l: number) => `hsl(${h} ${s}% ${l}%)`
const toHsla = (h: number, s: number, l: number, a: number) =>
  `hsl(${h} ${s}% ${l}% / ${a})`

// Base brand hue & saturation (slate/indigo-ish)
const BRAND_H = 222
const BRAND_S = 47

// Accent colors for status, info, errors etc.
const GREEN_H = 142
const GREEN_S = 72
const RED_H = 0
const RED_S = 72
const BLUE_H = 217
const BLUE_S = 91
const AMBER_H = 38
const AMBER_S = 92

// Light mode colors
const lightColors = {
  // Brand / primary
  primary: toHsl(BRAND_H, BRAND_S, 11), // ~#0f172a
  primaryHover: toHsl(BRAND_H, BRAND_S, 18), // ~#1e293b
  primaryMuted: toHsla(BRAND_H, BRAND_S, 20, 0.6),
  primaryMutedStrong: toHsla(BRAND_H, BRAND_S, 20, 0.8),

  // Text
  textDefault: toHsl(BRAND_H, BRAND_S, 11),
  textMuted: toHsla(BRAND_H, BRAND_S, 20, 0.7),
  textSubtle: toHsla(BRAND_H, BRAND_S, 40, 0.7),
  textOnPrimary: toHsl(0, 0, 100),

  // Surfaces
  surfaceBase: toHsl(0, 0, 100), // white
  surfaceElevated: toHsl(0, 0, 100),
  surfaceGlass: toHsla(0, 0, 100, 0.7),
  surfaceGlassStrong: toHsla(0, 0, 100, 0.8),
  surfaceOverlay: toHsla(0, 0, 100, 0.5),

  // Borders
  borderSubtle: toHsla(0, 0, 0, 0.08),
  borderSoft: toHsla(0, 0, 0, 0.1),
  borderGlass: toHsla(0, 0, 100, 0.3),
  borderAccentSoft: toHsla(0, 0, 0, 0.12),

  // Accents
  accentBlue: toHsl(BLUE_H, BLUE_S, 55), // ~#3b82f6
  accentBlueSoftBg: toHsla(BLUE_H, BLUE_S, 55, 0.1),
  accentBlueSoftBorder: toHsla(BLUE_H, BLUE_S, 55, 0.2),

  accentRed: toHsl(RED_H, RED_S, 47), // ~#dc2626
  accentRedSoftBg: toHsla(RED_H, RED_S, 47, 0.1),
  accentRedSoftBorder: toHsla(RED_H, RED_S, 47, 0.2),

  accentAmber: toHsl(AMBER_H, AMBER_S, 53), // ~#f59e0b

  accentGreen: toHsl(GREEN_H, GREEN_S, 47), // ~#22c55e
  accentGreenSoftBg: toHsla(GREEN_H, GREEN_S, 47, 0.06),
  accentGreenSoftBorder: toHsla(GREEN_H, GREEN_S, 47, 0.18),

  // Semantic backgrounds
  errorBg: toHsla(RED_H, RED_S, 47, 0.1),
  errorBorder: toHsla(RED_H, RED_S, 47, 0.2),
  errorText: toHsl(RED_H, RED_S, 40),
  errorTextSoft: toHsl(RED_H, RED_S, 30),

  // Utility
  blackSoft: toHsla(0, 0, 0, 0.12),
  blackSofter: toHsla(0, 0, 0, 0.08),
  backgroundSoft: toHsl(0, 0, 95),
}

// Dark mode colors
const darkColors = {
  // Brand / primary (inverted - light on dark)
  primary: toHsl(BRAND_H, BRAND_S, 90), // Light slate
  primaryHover: toHsl(BRAND_H, BRAND_S, 85),
  primaryMuted: toHsla(BRAND_H, BRAND_S, 80, 0.6),
  primaryMutedStrong: toHsla(BRAND_H, BRAND_S, 80, 0.8),

  // Text (light text on dark)
  textDefault: toHsl(0, 0, 95),
  textMuted: toHsla(0, 0, 80, 0.7),
  textSubtle: toHsla(0, 0, 70, 0.7),
  textOnPrimary: toHsl(BRAND_H, BRAND_S, 11), // Dark text on light primary

  // Surfaces (dark backgrounds)
  surfaceBase: toHsl(BRAND_H, BRAND_S, 11), // Dark slate
  surfaceElevated: toHsl(BRAND_H, BRAND_S, 15),
  surfaceGlass: toHsla(BRAND_H, BRAND_S, 15, 0.7),
  surfaceGlassStrong: toHsla(BRAND_H, BRAND_S, 15, 0.8),
  surfaceOverlay: toHsla(BRAND_H, BRAND_S, 11, 0.5),

  // Borders (lighter borders on dark)
  borderSubtle: toHsla(0, 0, 100, 0.1),
  borderSoft: toHsla(0, 0, 100, 0.15),
  borderGlass: toHsla(0, 0, 100, 0.2),
  borderAccentSoft: toHsla(0, 0, 100, 0.2),

  // Accents (slightly adjusted for dark mode)
  accentBlue: toHsl(BLUE_H, BLUE_S, 65),
  accentBlueSoftBg: toHsla(BLUE_H, BLUE_S, 65, 0.15),
  accentBlueSoftBorder: toHsla(BLUE_H, BLUE_S, 65, 0.3),

  accentRed: toHsl(RED_H, RED_S, 55),
  accentRedSoftBg: toHsla(RED_H, RED_S, 55, 0.15),
  accentRedSoftBorder: toHsla(RED_H, RED_S, 55, 0.3),

  accentAmber: toHsl(AMBER_H, AMBER_S, 60),

  accentGreen: toHsl(GREEN_H, GREEN_S, 55),
  accentGreenSoftBg: toHsla(GREEN_H, GREEN_S, 55, 0.12),
  accentGreenSoftBorder: toHsla(GREEN_H, GREEN_S, 55, 0.25),

  // Semantic backgrounds
  errorBg: toHsla(RED_H, RED_S, 55, 0.15),
  errorBorder: toHsla(RED_H, RED_S, 55, 0.3),
  errorText: toHsl(RED_H, RED_S, 60),
  errorTextSoft: toHsl(RED_H, RED_S, 50),

  // Utility
  blackSoft: toHsla(0, 0, 100, 0.15),
  blackSofter: toHsla(0, 0, 100, 0.1),
  backgroundSoft: toHsl(BRAND_H, BRAND_S, 8),
}

// Get theme-dependent colors
export function getColors(themeMode: ThemeMode = 'light') {
  return themeMode === 'dark' ? darkColors : lightColors
}

// Default export for backward compatibility (light mode)
export const colors = lightColors

export const radii = {
  s: 8,
  m: 10,
  l: 12,
  xl: 14,
  pill: 999,
  nav: 24,
}

export const shadows = {
  softNav: (themeMode: ThemeMode = 'light') =>
    themeMode === 'dark'
      ? `0 8px 32px hsl(0 0% 0% / 0.4)`
      : `0 8px 32px hsl(0 0% 0% / 0.1)`,
  softCard: (themeMode: ThemeMode = 'light') =>
    themeMode === 'dark'
      ? `0 12px 28px hsl(0 0% 0% / 0.5)`
      : `0 12px 28px hsl(0 0% 0% / 0.12)`,
  softCardLight: (themeMode: ThemeMode = 'light') =>
    themeMode === 'dark'
      ? `0 2px 8px hsl(0 0% 0% / 0.3)`
      : `0 2px 8px hsl(0 0% 0% / 0.04)`,
  softSticky: (themeMode: ThemeMode = 'light') =>
    themeMode === 'dark'
      ? `0 4px 12px hsl(0 0% 0% / 0.4)`
      : `0 4px 12px hsl(0 0% 0% / 0.1)`,
  dropdown: (themeMode: ThemeMode = 'light') =>
    themeMode === 'dark'
      ? `0 8px 24px hsl(0 0% 0% / 0.5)`
      : `0 8px 24px hsl(0 0% 0% / 0.12)`,
}

export const backgrounds = {
  landing: (themeMode: ThemeMode = 'light') =>
    themeMode === 'dark' ? toHsl(BRAND_H, BRAND_S, 8) : toHsl(0, 0, 95),
  pageSoftVertical: (themeMode: ThemeMode = 'light') =>
    themeMode === 'dark'
      ? `linear-gradient(to bottom, hsl(${BRAND_H} ${BRAND_S}% 11%) 0%, hsl(${BRAND_H} ${BRAND_S}% 11%) 10%, hsl(${BRAND_H} ${BRAND_S}% 13% / 0.35) 15%, hsl(${BRAND_H} ${BRAND_S}% 13% / 0.15) 20%, hsl(${BRAND_H} ${BRAND_S}% 11%) 30%, hsl(${BRAND_H} ${BRAND_S}% 11%) 70%, hsl(${BRAND_H} ${BRAND_S}% 13% / 0.15) 80%, hsl(${BRAND_H} ${BRAND_S}% 13% / 0.35) 85%, hsl(${BRAND_H} ${BRAND_S}% 11%) 90%, hsl(${BRAND_H} ${BRAND_S}% 11%) 100%)`
      : 'linear-gradient(to bottom, hsl(0 0% 100%) 0%, hsl(0 0% 100%) 10%, hsl(222 47% 96% / 0.35) 15%, hsl(222 47% 96% / 0.15) 20%, hsl(0 0% 100%) 30%, hsl(0 0% 100%) 70%, hsl(222 47% 96% / 0.15) 80%, hsl(222 47% 96% / 0.35) 85%, hsl(0 0% 100%) 90%, hsl(0 0% 100%) 100%)',
  proposalsSwipe: (themeMode: ThemeMode = 'light') =>
    themeMode === 'dark'
      ? `linear-gradient(to right, hsl(0 84% 60% / 0.45) 0%, hsl(0 84% 60% / 0.25) 10%, hsl(0 84% 60% / 0.1) 20%, hsl(${BRAND_H} ${BRAND_S}% 11%) 30%, hsl(${BRAND_H} ${BRAND_S}% 11%) 70%, hsl(142 72% 45% / 0.1) 80%, hsl(142 72% 45% / 0.25) 90%, hsl(142 72% 45% / 0.45) 100%)`
      : 'linear-gradient(to right, hsl(0 84% 60% / 0.45) 0%, hsl(0 84% 60% / 0.25) 10%, hsl(0 84% 60% / 0.1) 20%, hsl(0 0% 100%) 30%, hsl(0 0% 100%) 70%, hsl(142 72% 45% / 0.1) 80%, hsl(142 72% 45% / 0.25) 90%, hsl(142 72% 45% / 0.45) 100%)',
}

export const spacing = {
  xs: 4,
  sm: 6,
  m: 8,
  md: 10,
  lg: 12,
  xl: 16,
  xxl: 20,
  xxxl: 24,
}

export const typography = {
  fontFamily: "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
  h1: { size: 36, lineHeight: 1.2, weight: 700 },
  h2: { size: 24, lineHeight: 1.3, weight: 600 },
  body: { size: 15, lineHeight: 1.6, weight: 400 },
  caption: { size: 12, lineHeight: 1.4, weight: 400 },
}
