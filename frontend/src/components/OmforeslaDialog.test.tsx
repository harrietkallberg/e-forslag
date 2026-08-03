import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../hooks/useTheme.tsx'
import { OmforeslaDialog } from './OmforeslaDialog'

const proposal = {
  id: 'p1',
  municipality_safe_name: 'gavle',
  matter_id: 'm1',
  title: 'Bevara äldre träd',
  description: 'Kommunen bör inte fälla friska träd.',
  votes: 40,
  voting_active: true,
}

function renderDialog(onClose = vi.fn()) {
  return render(
    <ThemeProvider>
      <OmforeslaDialog
        proposal={proposal}
        hemkommunName="Falun"
        lamnalank="https://falun.example/lamna"
        onClose={onClose}
      />
    </ThemeProvider>,
  )
}

describe('Omföreslå two-step dialog', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'open',
      vi.fn(() => null),
    )
    Object.assign(navigator, {
      clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
    })
  })

  it('offers Kopiera then Omföreslå i Hemkommun', () => {
    renderDialog()

    const dialog = screen.getByRole('dialog')
    expect(dialog).toHaveTextContent('Falun')
    expect(screen.getByRole('button', { name: /^kopiera$/i })).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: /omföreslå i falun/i }),
    ).toBeInTheDocument()
  })

  it('Kopiera writes title and text without opening Lämnalänk', async () => {
    renderDialog()

    fireEvent.click(screen.getByRole('button', { name: /^kopiera$/i }))

    await waitFor(() => {
      expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
        expect.stringContaining('Bevara äldre träd'),
      )
      expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
        expect.stringContaining('Kommunen bör inte fälla friska träd.'),
      )
    })
    expect(window.open).not.toHaveBeenCalled()
  })

  it('Omföreslå i Hemkommun re-copies then opens Lämnalänk', async () => {
    const onClose = vi.fn()
    renderDialog(onClose)

    fireEvent.click(screen.getByRole('button', { name: /omföreslå i falun/i }))

    await waitFor(() => {
      expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
        expect.stringContaining('Bevara äldre träd'),
      )
      expect(vi.mocked(window.open).mock.calls[0]?.[0]).toBe(
        'https://falun.example/lamna',
      )
      expect(onClose).toHaveBeenCalled()
    })
  })

  it('Omföreslå still opens Lämnalänk when clipboard write fails', async () => {
    const onClose = vi.fn()
    Object.assign(navigator, {
      clipboard: { writeText: vi.fn().mockRejectedValue(new Error('denied')) },
    })
    renderDialog(onClose)

    fireEvent.click(screen.getByRole('button', { name: /omföreslå i falun/i }))

    await waitFor(() => {
      expect(vi.mocked(window.open).mock.calls[0]?.[0]).toBe(
        'https://falun.example/lamna',
      )
    })
    expect(screen.getByRole('dialog')).toHaveTextContent(/kunde inte kopiera/i)
    expect(onClose).not.toHaveBeenCalled()
  })
})
