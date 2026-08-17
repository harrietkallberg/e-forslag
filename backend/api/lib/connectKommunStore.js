/** Supabase adapter for staged connect (#51). */

const OMITTED_INFERENCE_STATUSES = new Set([
  'Avvisat utan publicering',
  'Ej längre listad',
])

/**
 * @param {import('@supabase/supabase-js').SupabaseClient} supabase
 */
export function createSupabaseConnectKommunStore(supabase) {
  return {
    async findBySafeName(safeName) {
      const { data, error } = await supabase
        .from('municipalities')
        .select('*')
        .eq('safe_name', safeName)
        .maybeSingle()
      if (error) throw error
      return data
    },
    async updateFeedUrls(safeName, feeds) {
      const { data, error } = await supabase
        .from('municipalities')
        .update(feeds)
        .eq('safe_name', safeName)
        .select('*')
        .single()
      if (error) throw error
      return data
    },
    async setInSystem(safeName, inSystem) {
      const { data, error } = await supabase
        .from('municipalities')
        .update({ in_system: inSystem })
        .eq('safe_name', safeName)
        .select('*')
        .single()
      if (error) throw error
      return data
    },
    async setVotingThreshold(safeName, threshold, manuallyVerified) {
      const { data, error } = await supabase
        .from('municipalities')
        .update({
          voting_threshold: threshold,
          voting_threshold_manually_verified: manuallyVerified,
        })
        .eq('safe_name', safeName)
        .select('*')
        .single()
      if (error) throw error
      return data
    },
    async listArchivedProposalsForInference(safeName) {
      const { data, error } = await supabase
        .from('proposals')
        .select('standardized_decision, votes')
        .eq('municipality_safe_name', safeName)
        .eq('voting_active', false)
      if (error) throw error
      return (data ?? []).filter(
        (row) =>
          row.standardized_decision &&
          !OMITTED_INFERENCE_STATUSES.has(row.standardized_decision),
      )
    },
  }
}
