import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { MunicipalityProvider, useMunicipality } from './MunicipalityContext'

function HemkommunProbe() {
  const { hemkommun, hemkommunName, setHemkommun } = useMunicipality()
  return (
    <div>
      <p data-testid="hemkommun">{hemkommun || '(none)'}</p>
      <p data-testid="hemkommun-name">{hemkommunName || '(none)'}</p>
      <button type="button" onClick={() => setHemkommun('stockholm', 'Stockholm')}>
        Set Hemkommun
      </button>
    </div>
  )
}

describe('Hemkommun store', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('makes Hemkommun retrievable after it is set', () => {
    render(
      <MunicipalityProvider>
        <HemkommunProbe />
      </MunicipalityProvider>,
    )

    expect(screen.getByTestId('hemkommun')).toHaveTextContent('(none)')
    fireEvent.click(screen.getByRole('button', { name: /set hemkommun/i }))
    expect(screen.getByTestId('hemkommun')).toHaveTextContent('stockholm')
    expect(screen.getByTestId('hemkommun-name')).toHaveTextContent('Stockholm')
  })

  it('persists Hemkommun across remounts', () => {
    const { unmount } = render(
      <MunicipalityProvider>
        <HemkommunProbe />
      </MunicipalityProvider>,
    )

    fireEvent.click(screen.getByRole('button', { name: /set hemkommun/i }))
    unmount()

    render(
      <MunicipalityProvider>
        <HemkommunProbe />
      </MunicipalityProvider>,
    )

    expect(screen.getByTestId('hemkommun')).toHaveTextContent('stockholm')
    expect(screen.getByTestId('hemkommun-name')).toHaveTextContent('Stockholm')
  })
})
