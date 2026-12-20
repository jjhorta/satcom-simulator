import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { fetchCsv, fileUrl } from '../../api/client'
import { useAuthStore } from '../../store/authStore'
import { Download, Ship, Radio, AlertTriangle } from 'lucide-react'

// Row shape of maritime_<name>_<dur>min.csv
// vessel_id, lane, timestamp_min, lat, lon, visible_sats, serving_sat, elevation_deg, connected
interface MRow {
  vessel_id: string
  lane: string
  timestamp_min: number
  lat: number
  lon: number
  visible_sats: number
  serving_sat: string
  elevation_deg: number | string
  connected: number
}

const num = (v: unknown): number => {
  const n = typeof v === 'number' ? v : parseFloat(String(v ?? ''))
  return Number.isFinite(n) ? n : 0
}

interface VesselSeries {
  id: string
  lane: string
  availability: number
  gaps: number
  longestGap: number
  handovers: number
  points: { t: number; connected: boolean; vis: number }[]
}

/** Group rows into per-vessel series ordered by time. */
function buildSeries(rows: MRow[]): VesselSeries[] {
  const byVessel = new Map<string, MRow[]>()
  for (const r of rows) {
    const k = String(r.vessel_id)
    if (!byVessel.has(k)) byVessel.set(k, [])
    byVessel.get(k)!.push(r)
  }

  const out: VesselSeries[] = []
  for (const [id, list] of byVessel) {
    list.sort((a, b) => num(a.timestamp_min) - num(b.timestamp_min))
    const points = list.map((r) => ({
      t: num(r.timestamp_min),
      connected: num(r.connected) === 1,
      vis: num(r.visible_sats),
    }))

    let connectedCount = 0
    let gaps = 0
    let run = 0
    let longest = 0
    let handovers = 0
    let prevServing: string | null = null

    for (let i = 0; i < points.length; i++) {
      if (points[i].connected) {
        connectedCount++
        if (run > 0) {
          gaps++
          longest = Math.max(longest, run)
          run = 0
        }
      } else {
        run++
      }
      const serving = String(list[i].serving_sat ?? '')
      if (points[i].connected && serving && prevServing && serving !== prevServing) handovers++
      if (points[i].connected && serving) prevServing = serving
    }
    if (run > 0) {
      gaps++
      longest = Math.max(longest, run)
    }

    out.push({
      id,
      lane: String(list[0].lane ?? ''),
      availability: points.length ? (100 * connectedCount) / points.length : 0,
      gaps,
      longestGap: longest,
      handovers,
      points,
    })
  }
  return out.sort((a, b) => a.availability - b.availability)
}

const availColour = (pct: number) =>
  pct >= 80 ? '#22c55e' : pct >= 50 ? '#eab308' : pct >= 20 ? '#f97316' : '#ef4444'

/** One horizontal strip per vessel: green = connected, red = gap. */
function Timeline({ series }: { series: VesselSeries[] }) {
  const tMin = Math.min(...series.flatMap((s) => s.points.map((p) => p.t)))
  const tMax = Math.max(...series.flatMap((s) => s.points.map((p) => p.t)))
  const span = tMax - tMin || 1

  return (
    <div className="space-y-1.5">
      {series.map((s) => (
        <div key={s.id} className="flex items-center gap-2">
          <span className="w-16 shrink-0 font-mono text-[10px] text-gray-400 truncate" title={`${s.id} · ${s.lane}`}>
            {s.id}
          </span>
          <div className="relative h-4 flex-1 overflow-hidden rounded bg-gray-900 border border-gray-800">
            {s.points.map((p, i) => (
              <div
                key={i}
                title={`${p.t} min · ${p.connected ? 'connected' : 'no link'} · ${p.vis} sats`}
                style={{
                  position: 'absolute',
                  left: `${((p.t - tMin) / span) * 100}%`,
                  width: `${Math.max(0.4, 100 / Math.max(1, s.points.length))}%`,
                  top: 0,
                  bottom: 0,
                  background: p.connected ? '#22c55e' : '#ef4444',
                  opacity: p.connected ? 0.9 : 0.75,
                }}
              />
            ))}
          </div>
          <span className="w-11 shrink-0 text-right font-mono text-[10px]" style={{ color: availColour(s.availability) }}>
            {s.availability.toFixed(0)}%
          </span>
        </div>
      ))}
      <div className="flex justify-between pl-[4.5rem] pr-12 text-[10px] text-gray-600">
        <span>{tMin} min</span>
        <span>{tMax} min</span>
      </div>
    </div>
  )
}

/** Mean visible-satellite count over time across the fleet. */
function VisChart({ series }: { series: VesselSeries[] }) {
  const tMin = Math.min(...series.flatMap((s) => s.points.map((p) => p.t)))
  const tMax = Math.max(...series.flatMap((s) => s.points.map((p) => p.t)))
  const span = tMax - tMin || 1

  const byT = new Map<number, number[]>()
  for (const s of series) {
    for (const p of s.points) {
      if (!byT.has(p.t)) byT.set(p.t, [])
      byT.get(p.t)!.push(p.vis)
    }
  }
  const pts = Array.from(byT.entries())
    .sort((a, b) => a[0] - b[0])
    .map(([t, vs]) => ({ t, mean: vs.reduce((a, b) => a + b, 0) / vs.length }))

  const maxVis = Math.max(1, ...pts.map((p) => p.mean))
  const W = 720
  const H = 150
  const padL = 40
  const padR = 12
  const padT = 10
  const padB = 26
  const sx = (t: number) => padL + ((t - tMin) / span) * (W - padL - padR)
  const sy = (v: number) => H - padB - (v / maxVis) * (H - padT - padB)
  const path = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${sx(p.t).toFixed(1)},${sy(p.mean).toFixed(1)}`).join(' ')

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ height: H }} role="img" aria-label="Mean visible satellites">
      {[0, 0.5, 1].map((f) => (
        <g key={f}>
          <line x1={padL} x2={W - padR} y1={sy(f * maxVis)} y2={sy(f * maxVis)} stroke="#374151" strokeWidth="1" strokeDasharray="3 3" />
          <text x={padL - 6} y={sy(f * maxVis) + 4} textAnchor="end" fontSize="10" fill="#9ca3af">{(f * maxVis).toFixed(1)}</text>
        </g>
      ))}
      <path d={path} fill="none" stroke="#06b6d4" strokeWidth="2" />
      <text x={(W + padL) / 2} y={H - 4} textAnchor="middle" fontSize="10" fill="#6b7280">Time (min)</text>
      <text x={10} y={padT + 6} fontSize="10" fill="#6b7280" transform={`rotate(-90 10 ${padT + 6})`} textAnchor="end">Mean sats</text>
    </svg>
  )
}

export default function MaritimeTimelineViewer({ jobId, filename }: { jobId: string; filename: string }) {
  const token = useAuthStore((s) => s.token)
  const [sel, setSel] = useState<string>('all')
  const { data, isLoading, isError } = useQuery<MRow[]>({
    queryKey: ['csv', jobId, filename],
    queryFn: () => fetchCsv(jobId, filename) as unknown as Promise<MRow[]>,
  })

  const series = useMemo(() => (data?.length ? buildSeries(data) : []), [data])
  const shown = sel === 'all' ? series : series.filter((s) => s.id === sel)

  const fleetAvail = series.length
    ? series.reduce((a, s) => a + s.availability, 0) / series.length
    : 0
  const worst = series.length ? series[0].availability : 0
  const totalGaps = series.reduce((a, s) => a + s.gaps, 0)
  const longestGap = series.reduce((a, s) => Math.max(a, s.longestGap), 0)

  const download = fileUrl(jobId, filename)

  if (isLoading) return <p className="text-sm text-gray-500 animate-pulse">Loading vessel timeline…</p>
  if (isError) return <p className="text-sm text-red-400">Failed to load maritime CSV.</p>
  if (!series.length) return <p className="text-sm text-gray-500">No rows in this CSV.</p>

  const cards: [string, string, typeof Ship][] = [
    ['Fleet availability', `${fleetAvail.toFixed(1)}%`, Ship],
    ['Worst vessel', `${worst.toFixed(1)}%`, AlertTriangle],
    ['Outage events', String(totalGaps), Radio],
    ['Longest gap', `${longestGap} steps`, AlertTriangle],
    ['Vessels', String(series.length), Ship],
    ['Time steps', String(series[0].points.length), Radio],
  ]

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 md:grid-cols-6 gap-2">
        {cards.map(([k, v, Icon]) => (
          <div key={k} className="rounded-lg bg-gray-900 border border-gray-800 px-3 py-2">
            <p className="flex items-center gap-1 text-[10px] uppercase tracking-wider text-gray-500">
              <Icon className="w-3 h-3" />{k}
            </p>
            <p className="text-sm font-semibold text-white">{v}</p>
          </div>
        ))}
      </div>

      <div className="rounded-lg border border-gray-800 bg-gray-950 p-3 space-y-2">
        <div className="flex items-center justify-between">
          <p className="text-xs font-medium text-gray-300">Connectivity timeline (green = linked, red = gap)</p>
          <select
            value={sel}
            onChange={(e) => setSel(e.target.value)}
            className="rounded bg-gray-900 border border-gray-700 px-2 py-1 text-xs text-gray-200"
          >
            <option value="all">All vessels</option>
            {series.map((s) => (
              <option key={s.id} value={s.id}>{s.id} ({s.lane})</option>
            ))}
          </select>
        </div>
        <Timeline series={shown} />
      </div>

      <div className="rounded-lg border border-gray-800 bg-gray-950 p-3">
        <p className="text-xs font-medium text-gray-300 mb-1">Mean visible satellites over time</p>
        <VisChart series={shown} />
      </div>

      <div className="rounded-lg border border-gray-800 overflow-hidden">
        <table className="w-full text-xs">
          <thead className="bg-gray-800/60 text-gray-500 uppercase tracking-wider">
            <tr>
              <th className="px-3 py-2 text-left">Vessel</th>
              <th className="px-3 py-2 text-left">Lane</th>
              <th className="px-3 py-2 text-right">Availability</th>
              <th className="px-3 py-2 text-right">Gaps</th>
              <th className="px-3 py-2 text-right">Longest</th>
              <th className="px-3 py-2 text-right">Handovers</th>
            </tr>
          </thead>
          <tbody>
            {series.map((s) => (
              <tr key={s.id} className="border-t border-gray-800/60 hover:bg-gray-900/40 cursor-pointer"
                  onClick={() => setSel(s.id === sel ? 'all' : s.id)}>
                <td className="px-3 py-1.5 font-mono text-white">{s.id}</td>
                <td className="px-3 py-1.5 text-gray-400">{s.lane}</td>
                <td className="px-3 py-1.5 text-right font-mono" style={{ color: availColour(s.availability) }}>
                  {s.availability.toFixed(1)}%
                </td>
                <td className="px-3 py-1.5 text-right font-mono text-gray-300">{s.gaps}</td>
                <td className="px-3 py-1.5 text-right font-mono text-gray-300">{s.longestGap}</td>
                <td className="px-3 py-1.5 text-right font-mono text-gray-300">{s.handovers}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="flex items-center gap-3 text-xs text-gray-500">
        <span>Rows are per vessel per step; gaps shorter than one step are not visible.</span>
        <a href={download} download className="ml-auto flex items-center gap-1 text-indigo-400 hover:text-indigo-300">
          <Download className="w-3.5 h-3.5" /> CSV
        </a>
      </div>
    </div>
  )
}
