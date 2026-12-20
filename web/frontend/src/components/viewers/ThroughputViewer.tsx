import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import { fetchCsv, fileUrl } from '../../api/client'
import { useAuthStore } from '../../store/authStore'
import { Download, Activity, Gauge, Signal } from 'lucide-react'

// Row shape of throughput_<name>_<dur>min.csv
// timestamp_min, lat, lon, sat_id, sat_name, ip_throughput_mbps, snr_db, margin_db, slant_range_km
interface TpRow {
  timestamp_min: number
  lat: number
  lon: number
  sat_id: string
  sat_name: string
  ip_throughput_mbps: number
  snr_db: number
  margin_db: number
  slant_range_km: number
}

const num = (v: unknown): number => {
  const n = typeof v === 'number' ? v : parseFloat(String(v ?? ''))
  return Number.isFinite(n) ? n : 0
}

const fmtMbps = (mbps: number) =>
  mbps >= 1000 ? `${(mbps / 1000).toFixed(2)} Gbps` : `${mbps.toFixed(2)} Mbps`

// ── Generic axis helpers for the hand-rolled SVG charts ──────────────────────
function niceMax(v: number): number {
  if (v <= 0) return 1
  const exp = Math.floor(Math.log10(v))
  const base = Math.pow(10, exp)
  const n = v / base
  const step = n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10
  return step * base
}

interface Series { x: number; y: number }

function LineChart({
  series, height = 200, yLabel, xLabel, colour = '#6366f1',
}: {
  series: Series[]
  height?: number
  yLabel: string
  xLabel: string
  colour?: string
}) {
  if (!series.length) return <p className="text-xs text-gray-500">No data to plot.</p>

  const W = 720
  const H = height
  const padL = 56
  const padR = 12
  const padT = 12
  const padB = 34

  const xs = series.map((s) => s.x)
  const ys = series.map((s) => s.y)
  const xMin = Math.min(...xs)
  const xMax = Math.max(...xs)
  const yMax = niceMax(Math.max(...ys))
  const xSpan = xMax - xMin || 1

  const sx = (x: number) => padL + ((x - xMin) / xSpan) * (W - padL - padR)
  const sy = (y: number) => H - padB - (y / yMax) * (H - padT - padB)

  const path = series.map((s, i) => `${i === 0 ? 'M' : 'L'}${sx(s.x).toFixed(1)},${sy(s.y).toFixed(1)}`).join(' ')
  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((f) => f * yMax)
  const xTicks = [0, 0.25, 0.5, 0.75, 1].map((f) => xMin + f * xSpan)

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ height }} role="img" aria-label={yLabel}>
      {yTicks.map((t, i) => (
        <g key={`y${i}`}>
          <line x1={padL} x2={W - padR} y1={sy(t)} y2={sy(t)} stroke="#374151" strokeWidth="1" strokeDasharray="3 3" />
          <text x={padL - 6} y={sy(t) + 4} textAnchor="end" fontSize="10" fill="#9ca3af">
            {t >= 1000 ? (t / 1000).toFixed(1) + 'k' : t.toFixed(t < 10 ? 2 : 0)}
          </text>
        </g>
      ))}
      {xTicks.map((t, i) => (
        <text key={`x${i}`} x={sx(t)} y={H - padB + 16} textAnchor="middle" fontSize="10" fill="#9ca3af">
          {t.toFixed(t < 10 ? 1 : 0)}
        </text>
      ))}
      <path d={path} fill="none" stroke={colour} strokeWidth="2" strokeLinejoin="round" />
      <text x={(W + padL) / 2} y={H - 4} textAnchor="middle" fontSize="10" fill="#6b7280">{xLabel}</text>
      <text x={12} y={padT + 8} fontSize="10" fill="#6b7280" transform={`rotate(-90 12 ${padT + 8})`} textAnchor="end">
        {yLabel}
      </text>
    </svg>
  )
}

function Histogram({
  values, height = 200, xLabel, colour = '#10b981', bins = 24,
}: {
  values: number[]
  height?: number
  xLabel: string
  colour?: string
  bins?: number
}) {
  if (!values.length) return <p className="text-xs text-gray-500">No data to plot.</p>

  const W = 720
  const H = height
  const padL = 56
  const padR = 12
  const padT = 12
  const padB = 34

  const min = Math.min(...values)
  const max = Math.max(...values)
  const span = max - min || 1
  const counts = new Array(bins).fill(0)
  for (const v of values) {
    const idx = Math.min(bins - 1, Math.floor(((v - min) / span) * bins))
    counts[idx]++
  }
  const cMax = Math.max(...counts) || 1

  const bw = (W - padL - padR) / bins
  const sy = (c: number) => H - padB - (c / cMax) * (H - padT - padB)

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ height }} role="img" aria-label={xLabel}>
      {[0, 0.5, 1].map((f) => (
        <g key={f}>
          <line x1={padL} x2={W - padR} y1={sy(f * cMax)} y2={sy(f * cMax)} stroke="#374151" strokeWidth="1" strokeDasharray="3 3" />
          <text x={padL - 6} y={sy(f * cMax) + 4} textAnchor="end" fontSize="10" fill="#9ca3af">
            {Math.round(f * cMax)}
          </text>
        </g>
      ))}
      {counts.map((c, i) => (
        <rect
          key={i}
          x={padL + i * bw + 0.5}
          y={sy(c)}
          width={Math.max(1, bw - 1)}
          height={H - padB - sy(c)}
          fill={colour}
          opacity={0.85}
        />
      ))}
      {[min, min + span / 2, max].map((t, i) => (
        <text key={i} x={padL + ((t - min) / span) * (W - padL - padR)} y={H - padB + 16} textAnchor="middle" fontSize="10" fill="#9ca3af">
          {t.toFixed(t < 10 ? 2 : 1)}
        </text>
      ))}
      <text x={(W + padL) / 2} y={H - 4} textAnchor="middle" fontSize="10" fill="#6b7280">{xLabel}</text>
    </svg>
  )
}

export default function ThroughputViewer({ jobId, filename }: { jobId: string; filename: string }) {
  const token = useAuthStore((s) => s.token)
  const { data, isLoading, isError } = useQuery<TpRow[]>({
    queryKey: ['csv', jobId, filename],
    queryFn: () => fetchCsv(jobId, filename) as unknown as Promise<TpRow[]>,
  })

  const stats = useMemo(() => {
    if (!data?.length) return null
    const rows = data.map((r) => ({
      ...r,
      t: num(r.timestamp_min),
      tp: num(r.ip_throughput_mbps),
      snr: num(r.snr_db),
      margin: num(r.margin_db),
      range: num(r.slant_range_km),
    }))

    const total = rows.reduce((s, r) => s + r.tp, 0)
    const mean = total / rows.length
    const sats = new Set(rows.map((r) => String(r.sat_id)))
    const times = Array.from(new Set(rows.map((r) => r.t))).sort((a, b) => a - b)

    // Aggregate total throughput per timestamp (sum across all links)
    const byTime = new Map<number, number>()
    for (const r of rows) byTime.set(r.t, (byTime.get(r.t) ?? 0) + r.tp)
    const series = times.map((t) => ({ x: t, y: byTime.get(t) ?? 0 }))

    const closed = rows.filter((r) => r.margin > 0)
    const sorted = rows.map((r) => r.tp).sort((a, b) => a - b)
    const p = (q: number) => sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))]

    return {
      rows: rows.length,
      sats: sats.size,
      times,
      series,
      total,
      mean,
      max: sorted[sorted.length - 1],
      p50: p(0.5),
      p95: p(0.95),
      closedPct: rows.length ? (100 * closed.length) / rows.length : 0,
      closedMean: closed.length ? closed.reduce((s, r) => s + r.tp, 0) / closed.length : 0,
      snrs: rows.map((r) => r.snr),
      ranges: rows.map((r) => r.range),
    }
  }, [data])

  const download = `${fileUrl(jobId, filename)}`

  if (isLoading) return <p className="text-sm text-gray-500 animate-pulse">Loading throughput data…</p>
  if (isError) return <p className="text-sm text-red-400">Failed to load throughput CSV.</p>
  if (!stats) return <p className="text-sm text-gray-500">No rows in this CSV.</p>

  const cards: [string, string, typeof Activity][] = [
    ['Mean link', fmtMbps(stats.mean), Activity],
    ['Peak link', fmtMbps(stats.max), Gauge],
    ['p95 link', fmtMbps(stats.p95), Signal],
    ['Links closed', `${stats.closedPct.toFixed(1)}%`, Activity],
    ['Satellites', String(stats.sats), Signal],
    ['Samples', String(stats.rows), Activity],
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

      <div className="rounded-lg border border-gray-800 bg-gray-950 p-3">
        <p className="text-xs font-medium text-gray-300 mb-1">Aggregate throughput over time</p>
        <LineChart series={stats.series} yLabel="Total Mbps" xLabel="Time (min)" colour="#6366f1" />
      </div>

      <div className="grid md:grid-cols-2 gap-3">
        <div className="rounded-lg border border-gray-800 bg-gray-950 p-3">
          <p className="text-xs font-medium text-gray-300 mb-1">Link throughput distribution</p>
          <Histogram values={stats.rows ? (data as TpRow[]).map((r) => num(r.ip_throughput_mbps)) : []} xLabel="Mbps per link" colour="#10b981" />
        </div>
        <div className="rounded-lg border border-gray-800 bg-gray-950 p-3">
          <p className="text-xs font-medium text-gray-300 mb-1">SNR distribution</p>
          <Histogram values={stats.snrs} xLabel="SNR (dB)" colour="#f59e0b" />
        </div>
      </div>

      <div className="flex items-center gap-3 text-xs text-gray-500">
        <span>
          {stats.times.length} time steps · {stats.sats} satellites · mean closed-link throughput{' '}
          {fmtMbps(stats.closedMean)}
        </span>
        <a href={download} download className="ml-auto flex items-center gap-1 text-indigo-400 hover:text-indigo-300">
          <Download className="w-3.5 h-3.5" /> CSV
        </a>
      </div>
    </div>
  )
}
