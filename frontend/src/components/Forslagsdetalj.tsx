import type { CSSProperties, ReactNode } from 'react'
import type { Proposal } from '../types'
import { progressPercent, statusLabel, statusTone } from '../lib/status'
import { useTheme } from '../hooks/useTheme.tsx'
import { brand, getColors, spacing } from '../theme'

const IMAGE_EXTENSIONS = new Set(['png', 'jpg', 'jpeg', 'gif', 'webp', 'svg', 'bmp'])

function isImageFile(name: string): boolean {
  const ext = name.split('.').pop()?.toLowerCase()
  return !!ext && IMAGE_EXTENSIONS.has(ext)
}

type Props = {
  proposal: Proposal
  onClose: () => void
  actions?: ReactNode
  /** Optional eyebrow above Status (e.g. municipality name on Hela Sverige). */
  eyebrow?: string
  /** Progress bar in Förslagsdetalj (also shown on compact cards). */
  showProgress?: boolean
  style?: CSSProperties
}

export function Forslagsdetalj({
  proposal,
  onClose,
  actions,
  eyebrow,
  showProgress = false,
  style,
}: Props) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const label = statusLabel(proposal)
  const tone = statusTone(proposal)

  return (
    <section
      role="region"
      aria-label="Förslagsdetalj"
      style={{
        padding: 24,
        borderRadius: 16,
        border: `1px solid ${brand.border}`,
        background: colors.surfaceElevated,
        color: brand.text,
        fontFamily: brand.font,
        ...style,
      }}
    >
      <div
        style={{
          display: 'flex',
          alignItems: 'flex-start',
          justifyContent: 'space-between',
          gap: 12,
        }}
      >
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
          {proposal.amne ? (
            <span
              style={{
                fontSize: 11,
                fontWeight: 700,
                color: brand.plumDark,
                background: brand.pillBg,
                borderRadius: 20,
                padding: '3px 9px',
              }}
            >
              {proposal.amne}
            </span>
          ) : null}
          {eyebrow ? (
            <span style={{ fontSize: 13, color: brand.textMuted, fontWeight: 600 }}>
              {eyebrow}
            </span>
          ) : null}
        </div>
        <button
          type="button"
          aria-label="Stäng detalj"
          onClick={onClose}
          style={{
            border: 'none',
            background: 'transparent',
            color: '#8a7d84',
            cursor: 'pointer',
            fontSize: 18,
            lineHeight: 1,
            padding: '2px 4px',
            flex: 'none',
          }}
        >
          ✕
        </button>
      </div>

      <h2
        style={{
          margin: '14px 0 10px',
          fontSize: 21,
          fontWeight: 700,
          lineHeight: 1.3,
          color: brand.text,
        }}
      >
        {proposal.title}
      </h2>

      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 14,
          marginBottom: showProgress ? 18 : spacing.md,
        }}
      >
        <span
          aria-label={`Status: ${label}`}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 6,
            fontSize: 13,
            fontWeight: 700,
            color: tone,
          }}
        >
          <span
            aria-hidden
            style={{
              width: 8,
              height: 8,
              borderRadius: '50%',
              background: tone,
              display: 'inline-block',
            }}
          />
          {label}
        </span>
        <span style={{ fontSize: 13, color: '#8a7d84' }}>{proposal.votes} röster</span>
      </div>

      {showProgress ? (
        <div
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={progressPercent(proposal)}
          aria-label="Statusprogress"
          style={{
            height: 6,
            borderRadius: 3,
            background: '#F0EDE9',
            marginBottom: 22,
            overflow: 'hidden',
          }}
        >
          <div
            style={{
              width: `${progressPercent(proposal)}%`,
              height: '100%',
              borderRadius: 3,
              background: tone,
            }}
          />
        </div>
      ) : null}

      {proposal.summary ? (
        <p style={{ margin: '0 0 12px', fontSize: 14.5, lineHeight: 1.65, color: '#4a3a42' }}>
          {proposal.summary}
        </p>
      ) : null}
      {proposal.description ? (
        <p style={{ margin: 0, fontSize: 14.5, lineHeight: 1.65, color: '#4a3a42' }}>
          {proposal.description}
        </p>
      ) : null}

      {proposal.files && proposal.files.length > 0 ? (
        <div style={{ marginTop: 18 }}>
          <h3
            style={{
              fontSize: 12,
              fontWeight: 700,
              textTransform: 'uppercase',
              letterSpacing: 0.4,
              color: brand.textMuted,
              margin: '0 0 8px',
            }}
          >
            Bifogade filer
          </h3>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
            {proposal.files.map((file) =>
              isImageFile(file.name) ? (
                <a
                  key={file.url}
                  href={file.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  title={file.name}
                  style={{
                    display: 'block',
                    borderRadius: 8,
                    overflow: 'hidden',
                    border: `1px solid ${brand.border}`,
                    flex: 'none',
                  }}
                >
                  <img
                    src={file.url}
                    alt={file.name}
                    style={{ width: 84, height: 84, objectFit: 'cover', display: 'block' }}
                  />
                </a>
              ) : (
                <a
                  key={file.url}
                  href={file.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                    fontSize: 13,
                    fontWeight: 600,
                    color: brand.plumDark,
                    textDecoration: 'none',
                    border: `1px solid ${brand.border}`,
                    borderRadius: 8,
                    padding: '6px 10px',
                    maxWidth: 200,
                  }}
                >
                  <span aria-hidden style={{ fontSize: 14, flex: 'none' }}>
                    📄
                  </span>
                  <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {file.name}
                  </span>
                </a>
              ),
            )}
          </div>
        </div>
      ) : null}

      {actions ? (
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: spacing.md,
            marginTop: 26,
          }}
        >
          {actions}
        </div>
      ) : null}
    </section>
  )
}
