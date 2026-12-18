import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { MapContainer, TileLayer, CircleMarker, Tooltip, Popup } from 'react-leaflet'
import { fetchGateways, createGateway, deleteGateway, type GatewayData } from '../api/client'
import type { LatLngExpression } from 'leaflet'

const BAND_COLORS: Record<string, string> = {
  vdes: '#22c55e',
  ais:  '#3b82f6',
  ku:   '#f59e0b',
}

export default function GroundStationMap({ height = '400px' }: { height?: string }) {
  const qc = useQueryClient()
  const { data: stations = [], isLoading } = useQuery({
    queryKey: ['groundStations'],
    queryFn: fetchGateways,
    staleTime: 60_000,
  })

  const [showAdd, setShowAdd] = useState(false)
  const [form, setForm] = useState({ id: '', name: '', latitude: 0, longitude: 0, tags: '' })

  const addMut = useMutation({
    mutationFn: () => createGateway({
      id: form.id, name: form.name, latitude: form.latitude, longitude: form.longitude,
      altitude_m: 0, min_elevation: 5.0, freq_bands: ['vdes', 'ais'],
      tags: form.tags.split(',').map(t => t.trim()).filter(Boolean),
    }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['groundStations'] }); setShowAdd(false); setForm({ id: '', name: '', latitude: 0, longitude: 0, tags: '' }) },
  })

  const delMut = useMutation({
    mutationFn: (id: string) => deleteGateway(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['groundStations'] }),
  })

  if (isLoading) return <div className="text-sm text-gray-500 animate-pulse">Loading gateways...</div>

  const center: LatLngExpression = [20, 0]

  return (
    <div>
      <div className="flex flex-wrap gap-1.5 mb-2">
        {stations.map((s: GatewayData) => (
          <span key={s.id}
            className="flex items-center gap-1 px-2 py-0.5 rounded-full text-xs
                       bg-gray-800 text-gray-300 border border-gray-700 group">
            <span className="w-2 h-2 rounded-full"
              style={{ backgroundColor: BAND_COLORS[s.freq_bands?.[0]] || '#6b7280' }} />
            {s.name}
            <button onClick={() => delMut.mutate(s.id)}
              className="ml-1 text-red-400 hover:text-red-300 opacity-0 group-hover:opacity-100 transition-opacity"
              title="Delete gateway">
              x
            </button>
          </span>
        ))}
        <button onClick={() => setShowAdd(!showAdd)}
          className="px-2 py-0.5 rounded-full text-xs bg-indigo-600 text-white hover:bg-indigo-500">
          + Add
        </button>
      </div>

      {showAdd && (
        <div className="mb-3 p-3 rounded-lg bg-gray-800 border border-gray-700 space-y-2">
          <div className="grid grid-cols-2 gap-2">
            <input placeholder="ID (e.g. my_station)" value={form.id}
              onChange={(e) => setForm(f => ({...f, id: e.target.value}))}
              className="px-2 py-1 rounded bg-gray-900 border border-gray-600 text-sm text-white" />
            <input placeholder="Name" value={form.name}
              onChange={(e) => setForm(f => ({...f, name: e.target.value}))}
              className="px-2 py-1 rounded bg-gray-900 border border-gray-600 text-sm text-white" />
            <input placeholder="Latitude" type="number" step="0.001" value={form.latitude || ''}
              onChange={(e) => setForm(f => ({...f, latitude: parseFloat(e.target.value) || 0}))}
              className="px-2 py-1 rounded bg-gray-900 border border-gray-600 text-sm text-white" />
            <input placeholder="Longitude" type="number" step="0.001" value={form.longitude || ''}
              onChange={(e) => setForm(f => ({...f, longitude: parseFloat(e.target.value) || 0}))}
              className="px-2 py-1 rounded bg-gray-900 border border-gray-600 text-sm text-white" />
          </div>
          <input placeholder="Tags (comma-separated, e.g. europe, custom)" value={form.tags}
            onChange={(e) => setForm(f => ({...f, tags: e.target.value}))}
            className="w-full px-2 py-1 rounded bg-gray-900 border border-gray-600 text-sm text-white" />
          <div className="flex gap-2">
            <button onClick={() => addMut.mutate()}
              disabled={!form.id || !form.name || addMut.isPending}
              className="px-3 py-1 rounded bg-green-600 text-white text-sm hover:bg-green-500 disabled:opacity-50">
              {addMut.isPending ? 'Adding...' : 'Add Gateway'}
            </button>
            <button onClick={() => setShowAdd(false)}
              className="px-3 py-1 rounded bg-gray-700 text-gray-300 text-sm hover:bg-gray-600">
              Cancel
            </button>
          </div>
          {addMut.isError && <p className="text-xs text-red-400">Error: {(addMut.error as Error).message}</p>}
        </div>
      )}

      <div className="rounded-lg border border-gray-800 overflow-hidden" style={{ height }}>
        <MapContainer center={center} zoom={2} className="h-full w-full"
          scrollWheelZoom={true}>
          <TileLayer
            attribution='&copy; <a href="https://openstreetmap.org">OSM</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          {stations.map((s: GatewayData) => (
            <CircleMarker
              key={s.id}
              center={[s.latitude, s.longitude]}
              radius={8}
              pathOptions={{
                color: BAND_COLORS[s.freq_bands?.[0]] || '#6b7280',
                fillColor: BAND_COLORS[s.freq_bands?.[0]] || '#6b7280',
                fillOpacity: 0.6,
                weight: 2,
              }}
            >
              <Tooltip direction="top" offset={[0, -10]}>
                <strong>{s.name}</strong>
                <br />
                <span className="text-xs">
                  {s.latitude.toFixed(2)}, {s.longitude.toFixed(2)}
                </span>
              </Tooltip>
              <Popup>
                <div className="text-xs space-y-1">
                  <div className="font-semibold">{s.name}</div>
                  <div>{s.latitude.toFixed(2)}, {s.longitude.toFixed(2)}</div>
                  <div>Bands: {s.freq_bands.join(', ')}</div>
                  <div>Tags: {s.tags.join(' . ')}</div>
                  <button onClick={() => { if (confirm('Delete gateway ' + s.name + '?')) delMut.mutate(s.id) }}
                    className="mt-1 px-2 py-0.5 rounded bg-red-600 text-white text-xs hover:bg-red-500">
                    Delete
                  </button>
                </div>
              </Popup>
            </CircleMarker>
          ))}
        </MapContainer>
      </div>
    </div>
  )
}