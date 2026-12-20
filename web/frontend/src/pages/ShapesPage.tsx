import { useState, useRef, useEffect } from 'react'
import { MapContainer, TileLayer, FeatureGroup, useMapEvents, useMap } from 'react-leaflet'
import type { LeafletEventHandlerFnMap } from 'leaflet'
import { EditControl } from 'react-leaflet-draw'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import 'leaflet-draw/dist/leaflet.draw.css'
import { ArrowLeft, Trash2, Download, Globe, CheckCircle2, MapPin, Save } from 'lucide-react'
import { Link } from 'react-router-dom'
import { apiBase } from '../api/client'
import { useAuthStore } from '../store/authStore'

// Fix leaflet default marker icons
delete (L.Icon.Default.prototype as any)._getIconUrl
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon-2x.png',
  iconUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon.png',
  shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-shadow.png',
})

interface Shape {
  id: string
  name: string
  type: 'polygon' | 'circle' | 'rectangle' | 'polyline'
  geojson: any
  color: string
}

const COLORS = ['#6366f1', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#ec4899', '#14b8a6']

let pendingCapture: ((layer: any) => void) | null = null

function CaptureHandler() {
  // react-leaflet-draw ships no type declarations, so its `draw` event family is
  // absent from LeafletEventHandlerFnMap. The cast must wrap the whole handlers
  // object: asserting only the `draw` value still makes TS check that literal
  // against the target type first. This object holds just that one handler.
  useMapEvents({
    draw: {
      created: (e: { layer: L.Layer }) => {
        if (pendingCapture) {
          pendingCapture(e.layer)
          pendingCapture = null
        }
      },
    },
  } as unknown as LeafletEventHandlerFnMap)
  return null
}

export default function ShapesPage() {
  const [shapes, setShapes] = useState<Shape[]>([])
  const [newName, setNewName] = useState('')
  const [pending, setPending] = useState(false)
  const [toast, setToast] = useState<string | null>(null)
  const [selectedShapeId, setSelectedShapeId] = useState<string | null>(null)
  const featureGroupRef = useRef<any>(null)
  const toastTimer = useRef<ReturnType<typeof setTimeout>>()
  const token = useAuthStore(s => s.token)
  const [loading, setLoading] = useState(true)

  // Load shapes from backend on mount
  useEffect(() => {
    (async () => {
      try {
        const res = await fetch(`${apiBase}/sim/shapes`, {
          headers: { Authorization: `Bearer ${token}` },
        })
        if (res.ok) {
          const data = await res.json()
          const features = data?.features ?? []
          if (features.length > 0) {
            const loaded: Shape[] = features.map((f: any, i: number) => ({
              id: crypto.randomUUID(),
              name: f.properties?.name || `Shape ${i + 1}`,
              type: (f.properties?.type || 'polygon') as Shape['type'],
              geojson: f,
              color: COLORS[i % COLORS.length],
            }))
            setShapes(loaded)
            showToast(`📂 Loaded ${loaded.length} saved shapes`)
          }
        }
      } catch {}
      setLoading(false)
    })()
  }, [])

  const handleSave = async () => {
    const features = shapes.map(s => ({
      type: 'Feature' as const,
      geometry: s.geojson.geometry,
      properties: { name: s.name, type: s.type, color: s.color },
    }))
    const gj = { type: 'FeatureCollection' as const, features }
    try {
      const res = await fetch(`${apiBase}/sim/shapes`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({ geojson: gj }),
      })
      if (res.ok) showToast(`💾 Saved ${features.length} shapes`)
      else showToast('⚠️ Save failed')
    } catch {
      showToast('⚠️ Save failed')
    }
  }

  useEffect(() => {
    return () => {
      if (toastTimer.current) clearTimeout(toastTimer.current)
    }
  }, [])

  const showToast = (msg: string) => {
    setToast(msg)
    if (toastTimer.current) clearTimeout(toastTimer.current)
    toastTimer.current = setTimeout(() => setToast(null), 2500)
  }

  const startDraw = () => {
    if (!newName.trim()) {
      showToast('Enter a shape name first')
      return
    }
    setPending(true)
    pendingCapture = (layer: any) => {
      const type = layer instanceof L.Polygon && !(layer instanceof L.Rectangle)
        ? 'polygon'
        : layer instanceof L.Rectangle
        ? 'rectangle'
        : layer instanceof L.Polyline
        ? 'polyline'
        : 'circle'

      const geojson = layer.toGeoJSON()
      const shape: Shape = {
        id: crypto.randomUUID(),
        name: newName.trim(),
        type,
        geojson,
        color: COLORS[shapes.length % COLORS.length],
      }

      setShapes(prev => [...prev, shape])
      setNewName('')
      setPending(false)
      setSelectedShapeId(shape.id)
      showToast(`✅ "${shape.name}" added`)
    }
    showToast('Draw the shape on the map...')
  }

  const removeShape = (id: string) => {
    setShapes(prev => prev.filter(s => s.id !== id))
    if (selectedShapeId === id) setSelectedShapeId(null)
  }

  const exportGeoJSON = () => {
    const features = shapes.map(s => ({
      type: 'Feature' as const,
      geometry: s.geojson.geometry,
      properties: { name: s.name, type: s.type, color: s.color },
    }))
    const gj = { type: 'FeatureCollection' as const, features }
    const blob = new Blob([JSON.stringify(gj, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'shapes.geojson'
    a.click()
    URL.revokeObjectURL(url)
    showToast(`📦 Exported ${shapes.length} shapes as GeoJSON`)
  }

  const fitToShape = (shape: Shape) => {
    // Use the GeoJSON coordinates to fit the map
    if (!featureGroupRef.current || !shape.geojson?.geometry?.coordinates) return
    try {
      const coords = shape.geojson.geometry.type === 'Polygon'
        ? shape.geojson.geometry.coordinates[0]
        : shape.geojson.geometry.coordinates
      const lats = coords.map((c: number[]) => c[1])
      const lons = coords.map((c: number[]) => c[0])
      const bounds = L.latLngBounds(
        L.latLng(Math.min(...lats), Math.min(...lons)),
        L.latLng(Math.max(...lats), Math.max(...lons))
      )
      const map = featureGroupRef.current._map
      if (map && bounds.isValid()) map.fitBounds(bounds, { padding: [20, 20] })
    } catch {}
  }

  return (
    <div className="min-h-screen bg-gray-950 text-white p-6">
      <div className="max-w-6xl mx-auto">
        <Link to="/" className="inline-flex items-center gap-2 text-sm text-gray-400 hover:text-white mb-6">
          <ArrowLeft className="w-4 h-4" /> Back to Dashboard
        </Link>

        <div className="flex items-center justify-between mb-6">
          <div>
            <h1 className="text-2xl font-bold">Custom Shapes</h1>
            <p className="text-sm text-gray-400">Draw analysis regions on the map. Then use them in simulations via <code className="text-indigo-300">--shape shapes.geojson</code></p>
          </div>
          <button
            onClick={exportGeoJSON}
            disabled={shapes.length === 0}
            className="flex items-center gap-2 px-4 py-2 rounded-lg bg-gray-800 border border-gray-700 text-sm hover:bg-gray-700 disabled:opacity-50"
          >
            <Download className="w-4 h-4" /> Export GeoJSON
          </button>
          <button
            onClick={handleSave}
            disabled={shapes.length === 0}
            className="flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-sm disabled:opacity-50"
          >
            <Save className="w-4 h-4" /> Save
          </button>
        </div>

        {/* Toast notification */}
        {toast && (
          <div className="fixed top-6 right-6 z-[9999] bg-gray-900 border border-gray-700 rounded-xl px-5 py-3 shadow-2xl animate-pulse text-sm">
            {toast}
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left: Shape List */}
          <div className="space-y-4">
            {/* Name input + Draw button */}
            <div className="bg-gray-900 border border-gray-800 rounded-xl p-5">
              <h2 className="text-sm font-semibold text-gray-300 mb-4">New Shape</h2>
              <div className="flex gap-2">
                <input
                  value={newName}
                  onChange={e => setNewName(e.target.value)}
                  placeholder="e.g. North Atlantic Corridor"
                  className="flex-1 px-3 py-2 rounded-lg bg-gray-800 border border-gray-700 text-sm text-white"
                  onKeyDown={e => e.key === 'Enter' && startDraw()}
                />
                <button
                  onClick={startDraw}
                  disabled={pending}
                  className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
                    pending
                      ? 'bg-emerald-600 text-white cursor-wait'
                      : 'bg-indigo-600 hover:bg-indigo-500 text-white'
                  }`}
                >
                  {pending ? 'Drawing...' : 'Draw'}
                </button>
              </div>
              <div className="flex items-center gap-2 mt-3 text-xs text-gray-500">
                <MapPin className="w-3 h-3" />
                <span>1. Name → 2. Draw on map → 3. Shape captured</span>
              </div>
              {pending && (
                <div className="mt-2 text-xs text-emerald-400 bg-emerald-900/30 rounded-lg px-3 py-2 border border-emerald-700/50">
                  Draw a polygon, rectangle, circle, or polyline on the map...
                </div>
              )}
            </div>

            {/* Shape list */}
            <div className="bg-gray-900 border border-gray-800 rounded-xl p-5">
              <h2 className="text-sm font-semibold text-gray-300 mb-4">Captured Shapes ({shapes.length})</h2>
              {shapes.length === 0 ? (
                <div className="text-center py-8 text-gray-500">
                  <Globe className="w-10 h-10 mx-auto mb-2 opacity-30" />
                  <p className="text-sm">No shapes yet.</p>
                  <p className="text-xs text-gray-600 mt-1">Enter a name, click Draw, then draw on the map.</p>
                </div>
              ) : (
                <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
                  {shapes.map(s => (
                    <div
                      key={s.id}
                      className={`flex items-center justify-between p-3 rounded-lg border cursor-pointer transition-colors ${
                        selectedShapeId === s.id
                          ? 'bg-indigo-900/30 border-indigo-500'
                          : 'bg-gray-800/50 border-gray-700/50 hover:border-gray-600'
                      }`}
                      onClick={() => {
                        setSelectedShapeId(s.id)
                        fitToShape(s)
                      }}
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <div className="w-3 h-3 rounded-full shrink-0" style={{ backgroundColor: s.color }} />
                        <div className="truncate">
                          <span className="text-sm">{s.name}</span>
                          <span className="text-xs text-gray-500 ml-2 uppercase">{s.type}</span>
                        </div>
                      </div>
                      <button
                        onClick={e => { e.stopPropagation(); removeShape(s.id) }}
                        className="p-1.5 rounded-lg hover:bg-gray-700 text-gray-400 hover:text-red-400 shrink-0"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Right: Map */}
          <div className="lg:col-span-2 bg-gray-900 border border-gray-800 rounded-xl overflow-hidden">
            <MapContainer
              center={[20, 0]}
              zoom={2}
              style={{ height: '520px', width: '100%' }}
              className="z-0"
            >
              <TileLayer
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
              />
              <FeatureGroup ref={featureGroupRef}>
                <EditControl
                  position="topright"
                  draw={{
                    rectangle: true,
                    polygon: true,
                    circle: true,
                    polyline: true,
                    marker: false,
                    circlemarker: false,
                  }}
                  edit={{ featureGroup: featureGroupRef.current }}
                />
                <CaptureHandler />
              </FeatureGroup>
            </MapContainer>
            <div className="flex items-center justify-between p-3 bg-gray-800/50 text-xs text-gray-400">
              <span>
                <strong>Tools:</strong> 
                <span className="ml-2 inline-flex items-center gap-1"><span className="w-2 h-2 rounded bg-indigo-400 inline-block"/> Polygon</span>
                <span className="ml-2 inline-flex items-center gap-1"><span className="w-2 h-2 rounded bg-emerald-400 inline-block"/> Rectangle</span>
                <span className="ml-2 inline-flex items-center gap-1"><span className="w-2 h-2 rounded bg-amber-400 inline-block"/> Circle</span>
                <span className="ml-2 inline-flex items-center gap-1"><span className="w-2 h-2 rounded bg-pink-400 inline-block"/> Polyline</span>
              </span>
              <span>Click a shape name to zoom to it</span>
            </div>
          </div>
        </div>

        <div className="bg-indigo-900/10 border border-indigo-800/30 rounded-xl p-4 mt-6">
          <p className="text-xs text-indigo-300">
            <CheckCircle2 className="w-3 h-3 inline-block mr-1" />
            Shapes are exported as GeoJSON for use with the CLI: <code className="text-indigo-200">satsim_radio.py heatmap --shape shapes.geojson --sats 66</code>
          </p>
        </div>
      </div>
    </div>
  )
}
