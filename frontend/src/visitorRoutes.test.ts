import { describe, expect, it } from 'vitest'
import { visitorRoutePaths } from './visitorRoutes'

describe('visitor route table', () => {
  it('keeps Startsida, Kommunsida, and Hela Sverige (/utforska) entry points', () => {
    expect(visitorRoutePaths).toEqual(
      expect.arrayContaining([
        '/',
        '/startsida',
        '/forslag/:municipality_safe_name',
        '/utforska',
      ]),
    )
  })

  it('does not expose Konto, Mina, or Uppladdning routes', () => {
    expect(visitorRoutePaths).not.toContain('/mina')
    expect(visitorRoutePaths).not.toContain('/konto')
    expect(visitorRoutePaths).not.toContain('/uppladdning')
  })

  it('does not include the ops page', () => {
    expect(visitorRoutePaths).not.toContain('/fancy-cat-ops')
  })
})
