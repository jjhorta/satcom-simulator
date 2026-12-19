import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { MapContainer, TileLayer, Polyline, CircleMarker, Tooltip, useMap } from 'react-leaflet'
import { fileUrl } from '../../api/client'
import { useAuthStore } from '../../store/authStore'
import { Ship } from 'lucide-react'

interface Summary {
  constellation: string; n_sats: number; n_vessels: number
  duration_min: number; step_min: number; min_elev_deg: number
  speed_kn: number; seed: number; lanes: string[]
  fleet_availability_pct: number; worst_vessel_availability_pct: number
  longest_gap_min: number; total_handovers: number
}
interface Vessel {
  id: string; lane: string; availability_pct: number; gap_count: number
  longest_gap_min: number; mean_gap_min: number; handovers: number
  mean_visible_sats: number
  track: [number, number, number, number][]   // [t_min, lat, lon, connected]
}
interface Payload { summary: Summary; vessels: Vessel[] }

const colour = (pct: number) => pct >= 80 ? '#22c55e' : pct >= 50 ? '#eab308' : pct >= 20 ? '#f97316' : '#ef4444'

function FitFleet({ vessels, step }: { vessels: Vessel[]; step: number }) {
  const map = useMap()
  const [t, setT] = useState(step)
  const pts = vessels.map((v) => {
    const i = Math.min(Math.floor(t / step), v.track.length - 1)
    const [_, lat, lon] = v.track[Math.max(0, i)]
    return [lat, lon] as [number, number]
  })
  useMemo(() => {
    if (!pts.length) return
    map.fitBounds(pts.length === 1 ? [pts[0], pts[0]] : pts, { padding: [24, 24] })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [vessels.length])
  return (
    <div className="absolute bottom-2 left-2 z-[1000] flex items-center gap-2 rounded bg-gray-900/90 px-2 py-1 text-xs">
      <span className="text-gray-400">t</span>
      <input type="range" min={0} max={step * (vessels[0]?.track.length - 1 || 0)} value={t}
             onChange={(e) => setT(Number(e.target.value))} className="w-40" />
      <span className="font-mono text-white">{t} min</span>
    </div>
  )
}

export default function MaritimeViewer({ jobId, filename }: { jobId: string; filename: string }) {
  const token = useAuthStore((s) => s.token)
  const { data, isLoading, isError } = useQuery<Payload>({
    queryKey: ['maritime', jobId, filename],
    queryFn: async () => {
      const r = await fetch(fileUrl(jobId, filename), { headers: token ? { Authorization: `Bearer ${token}` } : {} })
      if (!r.ok) throw new Error('fetch failed')
      return r.json()
    },
  })
  if (isLoading) return <p className="text-sm text-gray-500 animate-pulse">Loading fleet…</p>
  if (isError || !data) return <p className="text-sm text-red-400">Failed to load maritime data.</p>

  const { summary, vessels } = data
  const centre: [number, number] = [vessels[0]?.track[0]?.[1] ?? 20, vessels[0]?.track[0]?.[2] ?? 0]
  const stats: [string, string][] = [
    ['Fleet availability', `${summary.fleet_availability_pct}%`],
    ['Worst vessel', `${summary.worst_vessel_availability_pct}%`],
    ['Longest gap', `${summary.longest_gap_min} min`],
    ['Handovers', `${summary.total_handovers}`],
    ['Vessels', `${summary.n_vessels}`],
    ['Satellites', `${summary.n_sats}`],
  ]
  return (
    <div className="space-y-2">
      <div className="grid grid-cols-2 md:grid-cols-6 gap-2">
        {stats.map(([k, v]) => (
          <div key={k} className="rounded-lg bg-gray-900 border border-gray-800 px-3 py-2">
            <p className="text-[10px] uppercase tracking-wider text-gray-500">{k}</p>
            <p className="text-sm font-semibold text-white">{v}</p>
          </div>
        ))}
      </div>
      <div className="relative rounded-lg overflow-hidden border border-gray-800" style={{ height: 440 }}>
        <MapContainer center={centre} zoom={2} scrollWheelZoom className="w-full h-full" style={{ background: '#111827' }}>
          <TileLayer url="https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
                     attribution='&copy; <a href="https://carto.com/">CARTO</a>' maxZoom={14} />
          <FitFleet vessels={vessels} step={summary.step_min} />
          {vessels.map((v) => {
            const line = v.track.map(([_, lat, lon]) => [lat, lon] as [number, number])
            const end = line[line.length - 1]
            return (
              <div key={v.id}>
                <Polyline positions={line} pathOptions={{ color: colour(v.availability_pct), weight: 1.5, opacity: 0.5 }} />
                <CircleMarker center={end} radius={6} pathOptions={{ fillColor: colour(v.availability_pct), fillOpacity: 0.9, color: '#fff', weight: 1 }}>
                  <Tooltip>
                    <span className="font-mono text-xs">
                      <strong>{v.id}</strong> · {v.lane.replace(/_/g, ' ')}<br />
                      Availability: <strong>{v.availability_pct}%</strong><br />
                      Gaps: {v.gap_count} (longest {v.longest_gap_min} min) · Handovers: {v.handovers}<br />
                      Mean visible sats: {v.mean_visible_sats}
                    </span>
                  </Tooltip>
                </CircleMarker>
              </div>
            )
          })}
        </MapContainer>
      </div>
      <div className="flex flex-wrap items-center gap-3 text-xs text-gray-500">
        <span className="flex items-center gap-1"><Ship className="w-3.5 h-3.5" />{vessels.length} vessels, track coloured by availability</span>
        <span>Grey = unavailable</span>
        <span>Lanes: {summary.lanes.map((l) => l.replace(/_/g, ' ')).join(', ')}</span>
      </div>
    </div>
  )
}
