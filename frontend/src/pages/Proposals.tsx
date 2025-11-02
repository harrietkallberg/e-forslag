import { useEffect, useState } from 'react'
import { supabase } from '../lib/supabase'
import type { Proposal }  from '../types'

export default function Proposals() {
  const [proposals, setProposals] = useState<Proposal[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    async function fetchData() {
      const { data, error } = await supabase
        .from('proposals')
        .select('*')
        .order('created_at', { ascending: false })
        
        console.log('supabase data:', data);
        console.log('supabase error:', error);
        alert(`Rows: ${data?.length ?? 0}`);
      if (error) console.error(error)
      else setProposals(data ?? [])
      setLoading(false)
    }

    fetchData()
  }, [])

  if (loading) return <p style={{ padding: 24 }}>Laddar...</p>

  return (
    <div style={{ padding: 24, maxWidth: 900, margin: '0 auto' }}>
      <h1 style={{ fontSize: 24, marginBottom: 16 }}>Medborgarförslag</h1>

      {proposals.map((p) => (
        <div key={p.matter_id}
             style={{
               background: 'rgba(255,255,255,0.08)',
               border: '1px solid rgba(255,255,255,0.16)',
               borderRadius: 16,
               padding: 16,
               marginBottom: 12,
               backdropFilter: 'blur(8px)',
             }}>
          <h2>{p.title}</h2>
          {p.summary && <p style={{ opacity: 0.85 }}>{p.summary}</p>}
          <p style={{ opacity: 0.7, marginTop: 4 }}>
            Kommun: {p.municipality.toUpperCase()}<br/>
            Röster: {p.votes} · Status: {p.status}<br/>
            Aktiv: {p.proposal_active ? '✅ Ja' : '❌ Nej'}
          </p>
        </div>
      ))}
    </div>
  )
}
