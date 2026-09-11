import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { toPublicProposal } from './toPublicProposal.js'

describe('toPublicProposal', () => {
  const row = {
    id: 'p1',
    municipality_safe_name: 'falun',
    matter_id: '1234',
    title: 'Fler cykelbanor längs Åsgatan',
    votes: 12,
    voting_active: true,
    standardized_decision: 'Röstning pågår',
    rostlank: 'https://sjalvservice.falun.se/forslag/show/1234',
  }

  it('exposes Röstlänk for the Rösta CTA', () => {
    const pub = toPublicProposal(row)
    assert.equal(pub.rostlank, 'https://sjalvservice.falun.se/forslag/show/1234')
  })

  it('exposes null Röstlänk when the stored link is missing', () => {
    const { rostlank: _ignored, ...without } = row
    const pub = toPublicProposal(without)
    assert.equal(pub.rostlank, null)
  })

  it('shapes files down to {name, url}, hiding internal provenance fields', () => {
    const withFiles = {
      ...row,
      files: [
        {
          name: 'ChatGPT Image 17 juli 2026 23_45_01.png',
          source_url: 'https://sjalvservice.gavle.se/forslag/file/488861/0',
          storage_path: 'gavle/488861/0-ChatGPT_Image_17_juli_2026_23_45_01.png',
          storage_url:
            'https://xyz.supabase.co/storage/v1/object/public/proposal_files/gavle/488861/0-ChatGPT_Image_17_juli_2026_23_45_01.png',
        },
      ],
    }

    const pub = toPublicProposal(withFiles)
    assert.deepEqual(pub.files, [
      {
        name: 'ChatGPT Image 17 juli 2026 23_45_01.png',
        url: 'https://xyz.supabase.co/storage/v1/object/public/proposal_files/gavle/488861/0-ChatGPT_Image_17_juli_2026_23_45_01.png',
      },
    ])
    assert.equal(pub.files[0].source_url, undefined)
    assert.equal(pub.files[0].storage_path, undefined)
  })

  it('exposes an empty files array when the row has none', () => {
    const pub = toPublicProposal(row)
    assert.deepEqual(pub.files, [])
  })

  it('hides Bifogade filer on Avslutade even if a mirror URL is still stored', () => {
    const pub = toPublicProposal({
      ...row,
      voting_active: false,
      standardized_decision: 'Utredning pågår',
      files: [
        {
          name: 'skiss.png',
          source_url: 'https://sjalvservice.gavle.se/forslag/file/1',
          storage_path: 'gavle/1/0-skiss.png',
          storage_url:
            'https://xyz.supabase.co/storage/v1/object/public/proposal_files/gavle/1/0-skiss.png',
        },
      ],
    })
    assert.deepEqual(pub.files, [])
  })

  it('uses generated public_summary as the visitor summary when present', () => {
    const pub = toPublicProposal({
      ...row,
      summary: 'Kommunens källa',
      public_summary: 'Bygg en cykelväg längs älven så fler kan cykla tryggt.',
      description: 'Lång originaltext',
      classification_summary: 'Bygg cykelväg i Umeå',
    })
    assert.equal(
      pub.summary,
      'Bygg en cykelväg längs älven så fler kan cykla tryggt.',
    )
    assert.equal(pub.description, 'Lång originaltext')
    assert.equal(pub.classification_summary, undefined)
    assert.equal(pub.public_summary, undefined)
  })

  it('keeps source summary when no generated public_summary exists', () => {
    const pub = toPublicProposal({
      ...row,
      summary: 'Bygg ut cykelvägar',
      public_summary: null,
      description: 'Lång originaltext',
    })
    assert.equal(pub.summary, 'Bygg ut cykelvägar')
    assert.equal(pub.description, 'Lång originaltext')
  })

  it('returns the Utfall beside the Status, both under their own names (ADR 0015)', () => {
    const pub = toPublicProposal({
      ...row,
      voting_active: false,
      standardized_decision: 'Beslut fattat',
      utfall: 'Genomförs delvis',
    })
    assert.equal(pub.standardized_decision, 'Beslut fattat')
    assert.equal(pub.utfall, 'Genomförs delvis')
  })

  it('returns utfall as null when the Kommun has stated no outcome', () => {
    const pub = toPublicProposal(row)
    assert.equal(pub.utfall, null)
  })
})