import { apiRecordEfterfragan } from './api'

/** Fire-and-forget Efterfrågan when Hemkommun is set to a non-Ansluten kommun. */
export function recordEfterfraganIfNeeded(municipality: {
  in_system: boolean
  safe_name: string
}): void {
  if (municipality.in_system) return
  void apiRecordEfterfragan({
    municipality_safe_name: municipality.safe_name,
  }).catch(() => {
    /* outreach signal — never block Hemkommun set */
  })
}
