import { describe, expect, it } from 'vitest'
import * as api from './api'

describe('frontend API surface', () => {
  it('exposes proposals and municipalities for the visitor app', () => {
    expect(api).toHaveProperty('apiProposals')
    expect(api).toHaveProperty('apiMunicipalities')
  })

  it('does not expose user-proposal helpers on the visitor client', () => {
    expect(api).not.toHaveProperty('apiUserProposals')
    expect(api).not.toHaveProperty('apiCreateUserProposal')
    expect(api).not.toHaveProperty('apiDeleteUserProposal')
  })
})
