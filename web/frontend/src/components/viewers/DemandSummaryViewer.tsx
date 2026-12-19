import { useQuery } from '@tanstack/react-query'
import { fileUrl } from '../../api/client'
import { useAuthStore } from '../../store/authStore'

interface Summary {
  profile: string; cells: number; cells_with_any_supply: number
  total_demand_mbps: number; total_supplied_mbps: number; total_unmet_mbps: number
  coverage_satisfaction_pct: number
}

const fmt = (n: number) => n >= 1e6 ? `${(n / 1e6).toFixed(2)} Tbps` : n >= 1e3 ? `${(n / 1e3).toFixed(2)} Gbps` : `${n.toFixed(2)} Mbps`

export default function DemandSummaryViewer({ jobId, filename }: { jobId: string; filename: string }) {
  const token = useAuthStore((s) => s.token)
  const { data, isLoading, isError } = useQuery<Summary>({
    queryKey: ['demand-summary', jobId, filename],
    queryFn: async () => {
      const r = await fetch(fileUrl(jobId, filename), { headers: token ? { Authorization: `Bearer ${token}` } : {} })
      if (!r.ok) throw new Error('fetch failed')
      return r.json()
    },
  })
  if (isLoading) return <p className="text-xs text-gray-500 animate-pulse">Loading…</p>
  if (isError || !data) return <p className="text-xs text-red-400">Failed to load demand summary.</p>

  const cards: [string, string][] = [
    ['Profile', data.profile],
    ['Total demand', fmt(data.total_demand_mbps)],
    ['Supplied', fmt(data.total_supplied_mbps)],
    ['Unmet', fmt(data.total_unmet_mbps)],
    ['Satisfaction', `${data.coverage_satisfaction_pct}%`],
    ['Cells with supply', `${data.cells_with_any_supply} / ${data.cells}`],
  ]
  return (
    <div className="space-y-2">
      <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
        {cards.map(([k, v]) => (
          <div key={k} className="rounded-lg bg-gray-900 border border-gray-800 px-3 py-2">
            <p className="text-[10px] uppercase tracking-wider text-gray-500">{k}</p>
            <p className="text-sm font-semibold text-white">{v}</p>
          </div>
        ))}
      </div>
      <p className="text-xs text-gray-500">
        Per-cell local allocation: each cell only uses capacity from links that see it (optimistic bound).
        Per-cell detail is in the matching demand_*.csv.
      </p>
    </div>
  )
}
