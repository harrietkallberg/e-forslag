import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { MunicipalityProvider, useMunicipality } from './MunicipalityContext'

function HemkommunProbe() {
  const { hemkommun, hemkommunName, setHemkommun } = useMunicipality()
  return (
    <div>
      <p data-testid="hemkommun">{hemkommun || '(none)'}</p>
      <p data-testid="hemkommun-name">{hemkommunName || '(none)'}</p>
      <button type="button" onClick={() => setHemkommun('falun', 'Falun')}>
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
    expect(screen.getByTestId('hemkommun')).toHaveTextContent('falun')
    expect(screen.getByTestId('hemkommun-name')).toHaveTextContent('Falun')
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

    expect(screen.getByTestId('hemkommun')).toHaveTextContent('falun')
    expect(screen.getByTestId('hemkommun-name')).toHaveTextContent('Falun')
  })

  it('removes legacy Hemkommun keys when Hemkommun is written (#35)', () => {
    render(
      <MunicipalityProvider>
        <HemkommunProbe />
      </MunicipalityProvider>,
    )

    // Stale leftovers that can coexist after a partial rename.
    localStorage.setItem('selectedMunicipality', 'gavle')
    localStorage.setItem('selectedMunicipalityProper', 'Gävle')

    fireEvent.click(screen.getByRole('button', { name: /set hemkommun/i }))

    expect(localStorage.getItem('hemkommun')).toBe('falun')
    expect(localStorage.getItem('hemkommunProper')).toBe('Falun')
    expect(localStorage.getItem('selectedMunicipality')).toBeNull()
    expect(localStorage.getItem('selectedMunicipalityProper')).toBeNull()
  })

  it('migrates legacy Hemkommun keys on read and removes them (#35)', () => {
    localStorage.setItem('selectedMunicipality', 'gavle')
    localStorage.setItem('selectedMunicipalityProper', 'Gävle')

    render(
      <MunicipalityProvider>
        <HemkommunProbe />
      </MunicipalityProvider>,
    )

    expect(screen.getByTestId('hemkommun')).toHaveTextContent('gavle')
    expect(screen.getByTestId('hemkommun-name')).toHaveTextContent('Gävle')
    expect(localStorage.getItem('hemkommun')).toBe('gavle')
    expect(localStorage.getItem('hemkommunProper')).toBe('Gävle')
    expect(localStorage.getItem('selectedMunicipality')).toBeNull()
    expect(localStorage.getItem('selectedMunicipalityProper')).toBeNull()
  })

  it('migrates stored Göteborg Hemkommun goteborg to goteborg-1480 (#41)', () => {
    localStorage.setItem('hemkommun', 'goteborg')
    localStorage.setItem('hemkommunProper', 'Göteborg')

    render(
      <MunicipalityProvider>
        <HemkommunProbe />
      </MunicipalityProvider>,
    )

    expect(screen.getByTestId('hemkommun')).toHaveTextContent('goteborg-1480')
    expect(screen.getByTestId('hemkommun-name')).toHaveTextContent('Göteborg')
    expect(localStorage.getItem('hemkommun')).toBe('goteborg-1480')
  })

  it('persists new Göteborg Hemkommun as goteborg-1480 (#41)', () => {
    function SetGoteborgProbe() {
      const { hemkommun, setHemkommun } = useMunicipality()
      return (
        <div>
          <p data-testid="hemkommun">{hemkommun || '(none)'}</p>
          <button type="button" onClick={() => setHemkommun('goteborg', 'Göteborg')}>
            Set Göteborg
          </button>
        </div>
      )
    }

    render(
      <MunicipalityProvider>
        <SetGoteborgProbe />
      </MunicipalityProvider>,
    )

    fireEvent.click(screen.getByRole('button', { name: /set göteborg/i }))
    expect(screen.getByTestId('hemkommun')).toHaveTextContent('goteborg-1480')
    expect(localStorage.getItem('hemkommun')).toBe('goteborg-1480')
  })

  it('drops leftover legacy keys when new Hemkommun keys already exist (#35)', () => {
    localStorage.setItem('hemkommun', 'falun')
    localStorage.setItem('hemkommunProper', 'Falun')
    localStorage.setItem('selectedMunicipality', 'gavle')
    localStorage.setItem('selectedMunicipalityProper', 'Gävle')

    render(
      <MunicipalityProvider>
        <HemkommunProbe />
      </MunicipalityProvider>,
    )

    expect(screen.getByTestId('hemkommun')).toHaveTextContent('falun')
    expect(screen.getByTestId('hemkommun-name')).toHaveTextContent('Falun')
    expect(localStorage.getItem('selectedMunicipality')).toBeNull()
    expect(localStorage.getItem('selectedMunicipalityProper')).toBeNull()
  })
})
