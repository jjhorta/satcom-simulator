import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { MapContainer, TileLayer, Circle, CircleMarker, Tooltip } from 'react-leaflet'
import { Play, Pause, RotateCcw, Download } from 'lucide-react'
import 'leaflet/dist/leaflet.css'
import { fileUrl } from '../../api/client'
import { useAuthStore } from '../../store/authStore'

interface AnimFrame { t_min: number; lat: number[]; lon: number[] }
interface AnimData {
  meta: {
    constellation: string; n_sats: number; n_frames: number; step_min: number
    duration_min: number; min_elev_deg: number; altitude_km: number
    footprint_radius_km: number; epoch_utc: string
  }
  sats: string[]
  frames: AnimFrame[]
}

// Speed = simulated seconds per real second (NCAT-style 1x / 10x / 100x / 300x).
const SPEEDS = [1, 10, 100, 300, 1000]

export default function AnimationViewer({ jobId, filename }: { jobId: string; filename: string }) {
  const token = useAuthStore((s) => s.token)
  const url = fileUrl(jobId, filename)

  const { data, isLoading, isError } = useQuery<AnimData>({
    queryKey: ['anim', jobId, filename],
    queryFn: async () => {
      const r = await fetch(url, { headers: token ? { Authorization: `Bearer ${token}` } : {} })
      if (!r.ok) throw new Error('Failed to fetch animation')
      return r.json()
    },
  })

  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(100)
  const [simMin, setSimMin] = useState(0)          // simulated minutes since start
  const [showSats, setShowSats] = useState(true)
  const [showFootprints, setShowFootprints] = useState(true)
  const last = useRef<number | null>(null)

  const total = data ? data.meta.step_min * (data.meta.n_frames - 1) : 0

  useEffect(() => {
    if (!playing || !data) return
    let raf = 0
    const tick = (now: number) => {
      if (last.current != null) {
        const dtSec = (now - last.current) / 1000
        setSimMin((m) => {
          const nm = m + (dtSec * speed) / 60
          return nm >= total ? 0 : nm      // loop
        })
      }
      last.current = now
      raf = requestAnimationFrame(tick)
    }
    last.current = null
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [playing, speed, total, data])

  const idx = useMemo(() => {
    if (!data) return 0
    return Math.min(data.meta.n_frames - 1, Math.floor(simMin / data.meta.step_min))
  }, [data, simMin])

  if (isLoading) return <p className="text-xs text-gray-500 animate-pulse">Loading animation…</p>
  if (isError || !data) return <p className="text-xs text-red-400">Failed to load animation data.</p>

  const fr = data.frames[idx]
  const radiusM = data.meta.footprint_radius_km * 1000

  return (
    <div className="space-y-2">
      <div className="rounded-lg overflow-hidden border border-gray-800" style={{ height: 460 }}>
        <MapContainer center={[20, 0]} zoom={2} minZoom={1} worldCopyJump style={{ height: '100%', width: '100%' }}>
          <TileLayer
            attribution='&copy; OpenStreetMap'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          {fr.lat.map((la, i) => (
            <span key={i}>
              {showFootprints && (
                <Circle center={[la, fr.lon[i]]} radius={radiusM}
                        pathOptions={{ color: '#6366f1', weight: 1, fillOpacity: 0.08 }} />
              )}
              {showSats && (
                <CircleMarker center={[la, fr.lon[i]]} radius={3}
                              pathOptions={{ color: '#ef4444', fillColor: '#ef4444', fillOpacity: 1, weight: 1 }}>
                  <Tooltip>{data.sats[i]}</Tooltip>
                </CircleMarker>
              )}
            </span>
          ))}
        </MapContainer>
      </div>

      <div className="flex items-center gap-3 text-xs text-gray-300">
        <button onClick={() => setPlaying((p) => !p)}
                className="p-1.5 rounded bg-indigo-600 hover:bg-indigo-500 text-white" title={playing ? 'Pause' : 'Play'}>
          {playing ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}
        </button>
        <button onClick={() => { setSimMin(0); setPlaying(false) }}
                className="p-1.5 rounded bg-gray-800 hover:bg-gray-700" title="Restart">
          <RotateCcw className="w-4 h-4" />
        </button>
        <input type="range" min={0} max={total} step={data.meta.step_min} value={simMin}
               onChange={(e) => setSimMin(Number(e.target.value))} className="flex-1" />
        <span className="font-mono w-28 text-right">t = {fr.t_min} / {total} min</span>
      </div>

      <div className="flex flex-wrap items-center gap-4 text-xs text-gray-400">
        <span>Speed:</span>
        {SPEEDS.map((s) => (
          <button key={s} onClick={() => setSpeed(s)}
                  className={`px-2 py-0.5 rounded ${speed === s ? 'bg-indigo-600 text-white' : 'bg-gray-800 hover:bg-gray-700'}`}>
            {s}x
          </button>
        ))}
        <label className="flex items-center gap-1"><input type="checkbox" checked={showSats} onChange={(e) => setShowSats(e.target.checked)} /> Satellites</label>
        <label className="flex items-center gap-1"><input type="checkbox" checked={showFootprints} onChange={(e) => setShowFootprints(e.target.checked)} /> Footprints</label>
        <span className="ml-auto">{data.meta.n_sats} sats · footprint r = {data.meta.footprint_radius_km} km @ {data.meta.min_elev_deg}° elev</span>
        <a href={url} download className="flex items-center gap-1 text-indigo-400 hover:text-indigo-300">
          <Download className="w-3 h-3" /> JSON
        </a>
      </div>
    </div>
  )
}
