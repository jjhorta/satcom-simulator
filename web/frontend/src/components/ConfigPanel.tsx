import React from 'react'
import { useEffect, useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { fetchOptions, submitJob } from '../api/client'
import type { JobMode, OptionsResponse, ConstellationPreset, MultiShellPreset, ShellDef } from '../types'
import { Play, ChevronDown, Sparkles, FileText } from 'lucide-react'
import ReportConfirmModal from './ReportConfirmModal'

// ── Small field helpers ────────────────────────────────────────────────────────

type FieldProps = {
  label: string
  hint?: string
  children: React.ReactNode
}
function Field({ label, hint, children }: FieldProps) {
  return (
    <div>
      <label className="block text-xs font-medium text-gray-400 mb-1">
        {label}
        {hint && <span className="ml-1 text-gray-600">({hint})</span>}
      </label>
      {children}
    </div>
  )
}

const inputCls =
  'w-full px-2.5 py-1.5 rounded-md bg-gray-800 border border-gray-700 text-sm text-white ' +
  'focus:outline-none focus:ring-1 focus:ring-indigo-500'

const selectCls = inputCls

function NumberField({
  label, hint, value, onChange, min, max, step = 1,
}: {
  label: string; hint?: string; value: number
  onChange: (v: number) => void; min?: number; max?: number; step?: number
}) {
  return (
    <Field label={label} hint={hint}>
      <input
        type="number" className={inputCls} value={value} step={step}
        min={min} max={max}
        onChange={(e) => onChange(Number(e.target.value))}
      />
    </Field>
  )
}

function SelectField({
  label, hint, value, options, onChange,
}: {
  label: string; hint?: string; value: string
  options: string[]; onChange: (v: string) => void
}) {
  return (
    <Field label={label} hint={hint}>
      <select className={selectCls} value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map((o) => <option key={o}>{o}</option>)}
      </select>
    </Field>
  )
}

function Toggle({
  label, value, onChange,
}: { label: string; value: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex items-center gap-2 cursor-pointer">
      <div
        className={`relative w-9 h-5 rounded-full transition-colors ${value ? 'bg-indigo-600' : 'bg-gray-700'}`}
        onClick={() => onChange(!value)}
      >
        <span
          className={`absolute top-0.5 left-0.5 w-4 h-4 rounded-full bg-white shadow transition-transform ${value ? 'translate-x-4' : ''}`}
        />
      </div>
      <span className="text-sm text-gray-300">{label}</span>
    </label>
  )
}

// ── Default param values ───────────────────────────────────────────────────────

const defaultConstellation = {
  sats: 66, planes: 6, altitude: 600, phasing: 1, inclination: 87.4, sso: false, pattern: 'delta',
  backend: 'matplotlib',
}

// Multi-shell defaults mixed into mode defaults
const multiShellDefaults = {
  constellation: null, constellation_name: null, shells: null, max_sats: 250,
}

type SetFn = (key: string, val: unknown) => void

// ── Mode sections (constellation picker lives in the main component) ──────────


// ── Gateway multi-select picker ──────────────────────────────────────────────
function GatewayPicker({ value, onChange, gateways }: {
  value: string | null | undefined
  onChange: (v: string | null) => void
  gateways: import('../types').GatewayDef[]
}) {
  const selected = value ? value.split(';').filter(Boolean) : []
  const [open, setOpen] = useState(false)

  function toggle(id: string) {
    const next = selected.includes(id)
      ? selected.filter((s) => s !== id)
      : [...selected, id]
    onChange(next.length > 0 ? next.join(';') : null)
  }

  function selectRegion(tag: string) {
    const regionIds = gateways.filter((g) => g.tags.includes(tag)).map((g) => g.id)
    const next = [...new Set([...selected, ...regionIds])]
    onChange(next.join(';'))
  }

  const regions = [...new Set(gateways.flatMap((g) => g.tags))].sort()

  return (
    <div className="relative">
      <label className="block text-xs font-medium text-gray-400 mb-1">
        Feeder Gateways
        <span className="ml-1 text-gray-600">(click to select)</span>
      </label>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className="w-full px-2.5 py-1.5 rounded-md bg-gray-800 border border-gray-700 text-sm text-left text-white focus:outline-none focus:ring-1 focus:ring-indigo-500 flex items-center justify-between"
      >
        <span>{selected.length > 0 ? `${selected.length} gateways selected` : 'All defaults (21)'}</span>
        <ChevronDown className={`w-4 h-4 transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <div className="absolute z-50 mt-1 w-full max-h-64 overflow-y-auto rounded-md bg-gray-800 border border-gray-700 shadow-lg">
          <div className="p-2 border-b border-gray-700 flex flex-wrap gap-1">
            {regions.map((tag) => (
              <button key={tag} type="button" onClick={() => selectRegion(tag)}
                className="text-xs px-2 py-0.5 rounded bg-gray-700 text-gray-300 hover:bg-indigo-600 hover:text-white">
                {tag}
              </button>
            ))}
            <button type="button" onClick={() => onChange(null)}
              className="text-xs px-2 py-0.5 rounded bg-red-900/50 text-red-300 hover:bg-red-800">
              Clear
            </button>
          </div>
          {gateways.map((gw) => (
            <label key={gw.id} className="flex items-center gap-2 px-3 py-1.5 hover:bg-gray-700 cursor-pointer">
              <input type="checkbox" checked={selected.includes(gw.id)} onChange={() => toggle(gw.id)}
                className="w-3.5 h-3.5 rounded accent-indigo-500" />
              <span className="text-xs text-gray-300">{gw.name}</span>
              <span className="text-xs text-gray-600 ml-auto">{gw.latitude.toFixed(1)}, {gw.longitude.toFixed(1)}</span>
            </label>
          ))}
        </div>
      )}
    </div>
  )
}

function HeatmapFields({ p, set, opts }: { p: Record<string, unknown>; set: SetFn; opts: OptionsResponse }) {
  const isMultiActive = !!(p.constellation as string) || ((p.shells as ShellDef[]) ?? []).length > 0
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <SelectField label="Comms" value={p.comms as string} options={opts.comms_payloads} onChange={(v) => set('comms', v)} />
        <SelectField label="Sat type" value={p.platform as string} options={opts.platforms} onChange={(v) => set('platform', v)} />
        <SelectField label="Weather" value={p.weather as string} options={opts.weather_scenarios} onChange={(v) => set('weather', v)} />
        <NumberField label="Resolution" hint="°" value={p.res as number} min={0.5} max={20} step={0.5} onChange={(v) => set('res', v)} />
        <NumberField label="Min elevation" hint="°" value={p.min_elev as number} min={0} max={90} onChange={(v) => set('min_elev', v)} />
        {isMultiActive && (
          <NumberField label="Max sats" value={(p.max_sats as number) ?? 250} min={10} max={10000} onChange={(v) => set('max_sats', v)} />
        )}
      </div>
      <Toggle label="Bidirectional" value={p.bidi as boolean} onChange={(v) => set('bidi', v)} />
      <div className="grid grid-cols-2 gap-3 mt-2">
        <SelectField
          label="Architecture"
          value={(p.architecture as string) ?? 'regenerative-isl'}
          options={['regenerative-isl', 'bentpipe', 'store-forward']}
          onChange={(v) => set('architecture', v)}
        />
        <div className="flex items-end pb-1">
          <Toggle
            label="Dual-hop (feeder)"
            value={!!(p.dual_hop as boolean)}
            onChange={(v) => set('dual_hop', v)}
          />
        </div>
      </div>
      {(p.architecture as string) === 'bentpipe' && (
        <p className="text-xs text-gray-500 mt-1">
          Bent-pipe: coverage restricted to areas near ground stations (feeder link required)
        </p>
      )}
      {(p.architecture as string) === 'store-forward' && (
        <p className="text-xs text-gray-500 mt-1">
          Store-and-forward: data stored on satellite, forwarded when gateway visible
        </p>
      )}
      {(p.architecture as string) === 'regenerative-isl' && (
        <p className="text-xs text-gray-500 mt-1">
          Regenerative ISL: full inter-satellite routing via optical mesh
        </p>
      )}
      <GatewayPicker
        value={p.gateways as string | null}
        onChange={(v) => set('gateways', v)}
        gateways={opts.gateways ?? []}
      />
    </div>
  )
}

function SkyFields({ p, set, opts }: { p: Record<string, unknown>; set: SetFn; opts: OptionsResponse }) {
  const isMultiActive = !!(p.constellation as string) || ((p.shells as ShellDef[]) ?? []).length > 0
  return (
    <div className="space-y-3">
      <SelectField label="Location" value={p.location as string} options={opts.locations} onChange={(v) => set('location', v)} />
      <Toggle label="Coverage pass" value={p.coverage as boolean} onChange={(v) => set('coverage', v)} />
      <div className="grid grid-cols-2 gap-3">
        <SelectField label="Comms" value={p.comms as string} options={opts.comms_payloads} onChange={(v) => set('comms', v)} />
        <SelectField label="Sat type" value={p.platform as string} options={opts.platforms} onChange={(v) => set('platform', v)} />
        <SelectField label="Weather" value={p.weather as string} options={opts.weather_scenarios} onChange={(v) => set('weather', v)} />
        <NumberField label="Duration" hint="h" value={p.duration as number} min={1} max={168} onChange={(v) => set('duration', v)} />
        <NumberField label="Speed" hint="×" value={p.speed as number} min={1} max={3600} onChange={(v) => set('speed', v)} />
        {isMultiActive && (
          <NumberField label="Max sats" value={(p.max_sats as number) ?? 250} min={10} max={10000} onChange={(v) => set('max_sats', v)} />
        )}
      </div>
      <div className="grid grid-cols-2 gap-x-4">
        <Toggle label="Bidirectional" value={p.bidi as boolean} onChange={(v) => set('bidi', v)} />
        <Toggle label="Trails" value={p.trails as boolean} onChange={(v) => set('trails', v)} />
      </div>
    </div>
  )
}

function OrbitFields({ p, set, opts }: { p: Record<string, unknown>; set: SetFn; opts: OptionsResponse }) {
  const isMultiActive = !!(p.constellation as string) || ((p.shells as ShellDef[]) ?? []).length > 0
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <SelectField label="Comms" value={p.comms as string} options={opts.comms_payloads} onChange={(v) => set('comms', v)} />
        <SelectField label="Sat type" value={p.platform as string} options={opts.platforms} onChange={(v) => set('platform', v)} />
        <NumberField label="Min elevation" hint="°" value={p.min_elev as number} min={0} max={90} onChange={(v) => set('min_elev', v)} />
        <NumberField label="Duration" hint="h" value={p.duration as number} min={1} max={168} onChange={(v) => set('duration', v)} />
        {isMultiActive && (
          <NumberField label="Max sats" value={(p.max_sats as number) ?? 250} min={10} max={10000} onChange={(v) => set('max_sats', v)} />
        )}
      </div>
      <div className="grid grid-cols-2 gap-x-4 gap-y-2">
        <Toggle label="Trails"          value={p.trails as boolean}           onChange={(v) => set('trails', v)} />
        <Toggle label="Map"             value={p.map as boolean}              onChange={(v) => set('map', v)} />
        <Toggle label="Beam footprints" value={p.beams as boolean}            onChange={(v) => set('beams', v)} />
        <Toggle label="Coverage fill"   value={(p.fill as boolean) ?? false}  onChange={(v) => set('fill', v)} />
      </div>
    </div>
  )
}

function TrackFields({ p, set }: { p: Record<string, unknown>; set: SetFn; opts: OptionsResponse }) {
  return (
    <div className="grid grid-cols-2 gap-3 items-end">
      <NumberField label="Duration" hint="h" value={p.duration as number} min={1} max={168} onChange={(v) => set('duration', v)} />
      <div className="pb-1"><Toggle label="Map" value={p.map as boolean} onChange={(v) => set('map', v)} /></div>
    </div>
  )
}

const DEFAULT_REPORT_ROUTES = ['titan_corridor', 'roaring_passage', 'borealis_run']

function FullReportFields({ p, set, opts }: { p: Record<string, unknown>; set: SetFn; opts: OptionsResponse }) {
  const allRoutes = [...opts.sea_routes, ...opts.arctic_routes]
  const selected  = (p.reportRoutes as string[]) ?? DEFAULT_REPORT_ROUTES

  function toggle(route: string) {
    const next = selected.includes(route)
      ? selected.filter((r) => r !== route)
      : [...selected, route]
    set('reportRoutes', next)
  }

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <SelectField label="Comms" value={p.comms as string} options={opts.comms_payloads} onChange={(v) => set('comms', v)} />
        <SelectField label="Sat type" value={p.platform as string} options={opts.platforms} onChange={(v) => set('platform', v)} />
      </div>
      <Field label="Routes to analyse">
        <div className="space-y-1.5 mt-1 max-h-40 overflow-y-auto pr-1">
          {allRoutes.map((r) => (
            <label key={r} className="flex items-center gap-2 cursor-pointer group">
              <input
                type="checkbox"
                checked={selected.includes(r)}
                onChange={() => toggle(r)}
                className="w-3.5 h-3.5 rounded accent-indigo-500"
              />
              <span className="text-xs text-gray-300 group-hover:text-white">{r}</span>
            </label>
          ))}
        </div>
        <p className="text-xs text-gray-600 mt-1">{selected.length} route{selected.length !== 1 ? 's' : ''} selected</p>
      </Field>
    </div>
  )
}

function RouteFields({ p, set, opts }: { p: Record<string, unknown>; set: SetFn; opts: OptionsResponse }) {
  const allRoutes = [...opts.sea_routes, ...opts.arctic_routes]
  const isMultiActive = !!(p.constellation as string) || ((p.shells as ShellDef[]) ?? []).length > 0
  return (
    <div className="space-y-3">
      <SelectField label="Route" value={p.route as string} options={allRoutes} onChange={(v) => set('route', v)} />
      <div className="grid grid-cols-2 gap-3">
        <SelectField label="Comms" value={p.comms as string} options={opts.comms_payloads} onChange={(v) => set('comms', v)} />
        <SelectField label="Sat type" value={p.platform as string} options={opts.platforms} onChange={(v) => set('platform', v)} />
        <SelectField label="Weather" value={p.weather as string} options={opts.weather_scenarios} onChange={(v) => set('weather', v)} />
        <NumberField label="Duration" hint="h" value={p.duration as number} min={1} max={168} onChange={(v) => set('duration', v)} />
        <NumberField label="Speed" hint="kn" value={p.speed as number} min={1} max={50} onChange={(v) => set('speed', v)} />
        <NumberField label="Min elevation" hint="°" value={p.min_elev as number} min={0} max={90} onChange={(v) => set('min_elev', v)} />
        {isMultiActive && (
          <NumberField label="Max sats" value={(p.max_sats as number) ?? 250} min={10} max={10000} onChange={(v) => set('max_sats', v)} />
        )}
      </div>
      <div className="grid grid-cols-2 gap-x-4">
        <Toggle label="Bidirectional" value={p.bidi as boolean} onChange={(v) => set('bidi', v)} />
        <Toggle label="Trails" value={p.trails as boolean} onChange={(v) => set('trails', v)} />
      </div>
    </div>
  )
}

const DEMAND_PROFILES = ['rural', 'urban', 'maritime', 'aviation', 'mixed']

function MaritimeFields({ p, set, opts }: { p: Record<string, unknown>; set: SetFn; opts: OptionsResponse }) {
  const isMultiActive = !!(p.constellation as string) || ((p.shells as ShellDef[])?.length ?? 0) > 0
  const allLanes = [...opts.sea_routes, ...opts.arctic_routes]
  const chosen: string[] = (p.lanes as string[]) ?? []
  const toggleLane = (name: string) => set('lanes', chosen.includes(name) ? chosen.filter((l) => l !== name) : [...chosen, name])
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <NumberField label="Vessels" value={p.vessels as number} min={1} max={500} onChange={(v) => set('vessels', v)} />
        <NumberField label="Speed" hint="kn" value={p.speed_kn as number} min={1} max={40} step={0.5} onChange={(v) => set('speed_kn', v)} />
        <NumberField label="Min elevation" hint="°" value={p.min_elev as number} min={0} max={90} onChange={(v) => set('min_elev', v)} />
        <NumberField label="Seed" value={p.seed as number} min={0} max={99999} onChange={(v) => set('seed', v)} />
        <NumberField label="Duration" hint="min" value={p.duration as number} min={1} max={1440} onChange={(v) => set('duration', v)} />
        <NumberField label="Snapshot step" hint="min" value={p.step as number} min={1} max={30} onChange={(v) => set('step', v)} />
        {isMultiActive && (
          <NumberField label="Max sats" value={(p.max_sats as number) ?? 250} min={10} max={10000} onChange={(v) => set('max_sats', v)} />
        )}
      </div>
      <div className="space-y-2">
        <label className="block text-xs font-medium text-gray-300">Shipping lanes</label>
        <div className="flex flex-wrap gap-1">
          {allLanes.map((lane) => (
            <button
              key={lane}
              type="button"
              onClick={() => toggleLane(lane)}
              className={`px-2 py-0.5 rounded-full text-xs transition-colors ${chosen.includes(lane)
                ? 'bg-indigo-500/30 text-indigo-200 border border-indigo-400/50'
                : 'bg-gray-800 text-gray-400 border border-gray-700 hover:text-white'}`}
            >
              {lane.replace(/_/g, ' ')}
            </button>
          ))}
        </div>
        <p className="text-xs text-gray-500">{chosen.length ? `${chosen.length} selected` : 'All sea routes'}</p>
      </div>
    </div>
  )
}

function ThroughputFields({ p, set, opts }: { p: Record<string, unknown>; set: SetFn; opts: OptionsResponse }) {
  const isMultiActive = !!(p.constellation as string) || ((p.shells as ShellDef[])?.length ?? 0) > 0
  const demand = (p.demand as string | null) ?? 'none'
  const cfg: Record<string, unknown> = (() => { try { return p.demand_config ? JSON.parse(p.demand_config as string) : {} } catch { return {} } })()
  const setCfg = (k: string, v: number | undefined) => {
    const next = { ...cfg }
    if (v === undefined || Number.isNaN(v)) delete next[k]; else next[k] = v
    set('demand_config', Object.keys(next).length ? JSON.stringify(next) : null)
  }
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <SelectField label="Comms" value={p.comms as string} options={opts.comms_payloads} onChange={(v) => set('comms', v)} />
        <SelectField label="Weather" value={p.weather as string} options={opts.weather_scenarios} onChange={(v) => set('weather', v)} />
        <NumberField label="Resolution" hint="°" value={p.res as number} min={1} max={30} step={1} onChange={(v) => set('res', v)} />
        <NumberField label="Min elevation" hint="°" value={p.min_elev as number} min={0} max={90} onChange={(v) => set('min_elev', v)} />
        <NumberField label="Duration" hint="min" value={p.duration as number} min={1} max={1440} onChange={(v) => set('duration', v)} />
        <NumberField label="Snapshot step" hint="min" value={p.step as number} min={1} max={120} onChange={(v) => set('step', v)} />
        {isMultiActive && (
          <NumberField label="Max sats" value={(p.max_sats as number) ?? 250} min={10} max={10000} onChange={(v) => set('max_sats', v)} />
        )}
      </div>
      <div className="grid grid-cols-2 gap-3">
        <SelectField label="Demand profile" value={demand} options={['none', ...DEMAND_PROFILES]}
                     onChange={(v) => { set('demand', v === 'none' ? null : v); if (v === 'none') set('demand_config', null) }} />
      </div>
      {demand !== 'none' && (
        <div className="grid grid-cols-2 gap-3">
          <NumberField label="Terminals / km²" hint="override" value={(cfg.terminals_per_km2 as number) ?? 0} min={0} max={1000} step={0.01}
                       onChange={(v) => setCfg('terminals_per_km2', v > 0 ? v : undefined)} />
          <NumberField label="Mbps / terminal" hint="override" value={(cfg.bandwidth_per_terminal_mbps as number) ?? 0} min={0} max={10000} step={0.1}
                       onChange={(v) => setCfg('bandwidth_per_terminal_mbps', v > 0 ? v : undefined)} />
        </div>
      )}
      {demand !== 'none' && <p className="text-xs text-gray-500">0 = use the profile default. Adds demand_*.csv / demand_*.json to the outputs.</p>}
    </div>
  )
}

function AnimateFields({ p, set }: { p: Record<string, unknown>; set: SetFn; opts: OptionsResponse }) {
  const isMultiActive = !!(p.constellation as string) || ((p.shells as ShellDef[])?.length ?? 0) > 0
  return (
    <div className="grid grid-cols-2 gap-3">
      <NumberField label="Duration" hint="min" value={p.duration as number} min={1} max={1440} onChange={(v) => set('duration', v)} />
      <NumberField label="Frame step" hint="min" value={p.step as number} min={1} max={60} onChange={(v) => set('step', v)} />
      <NumberField label="Min elevation" hint="°" value={p.min_elev as number} min={0} max={90} onChange={(v) => set('min_elev', v)} />
      {isMultiActive && (
        <NumberField label="Max sats" value={(p.max_sats as number) ?? 250} min={10} max={10000} onChange={(v) => set('max_sats', v)} />
      )}
    </div>
  )
}

function LatencyFields({ p, set, opts }: { p: Record<string, unknown>; set: SetFn; opts: OptionsResponse }) {
  const isMultiActive = !!(p.constellation as string) || ((p.shells as ShellDef[])?.length ?? 0) > 0
  const locOptions = opts.locations
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <SelectField label="From" value={p.from_location as string} options={locOptions} onChange={(v) => set('from_location', v)} />
        <SelectField label="To"   value={p.to_location as string}   options={locOptions} onChange={(v) => set('to_location', v)} />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <NumberField label="Duration" hint="min" value={p.duration as number} min={1} max={1440} onChange={(v) => set('duration', v)} />
        <NumberField label="Step"     hint="min" value={p.step as number}     min={1} max={60}   onChange={(v) => set('step', v)} />
        <NumberField label="ISL range" hint="km" value={p.isl_range as number} min={100} max={20000} onChange={(v) => set('isl_range', v)} />
        <NumberField label="Switching delay" hint="ms" value={p.switching_delay as number} min={0} max={50} onChange={(v) => set('switching_delay', v)} />
        <NumberField label="Min elevation" hint="°" value={p.min_elev as number} min={0} max={90} onChange={(v) => set('min_elev', v)} />
        {isMultiActive && (
          <NumberField label="Max sats" value={(p.max_sats as number) ?? 250} min={10} max={10000} onChange={(v) => set('max_sats', v)} />
        )}
      </div>
      <Toggle label="Disable fiber baseline" value={p.no_fiber as boolean} onChange={(v) => set('no_fiber', v)} />
      <div className="grid grid-cols-2 gap-3 mt-2">
        <SelectField
          label="Architecture"
          value={(p.architecture as string) ?? 'regenerative-isl'}
          options={['regenerative-isl', 'bentpipe', 'store-forward']}
          onChange={(v) => set('architecture', v)}
        />
        <div className="flex items-end pb-1">
          <Toggle
            label="Dual-hop (feeder)"
            value={!!(p.dual_hop as boolean)}
            onChange={(v) => set('dual_hop', v)}
          />
        </div>
      </div>
      {(p.architecture as string) === 'bentpipe' && (
        <p className="text-xs text-gray-500 mt-1">
          Bent-pipe: no ISL routing. Direct user to sat to gateway only.
        </p>
      )}
      {(p.architecture as string) === 'store-forward' && (
        <p className="text-xs text-gray-500 mt-1">
          Store-and-forward: data stored on satellite, forwarded when gateway visible. Higher latency, full coverage.
        </p>
      )}
      {(p.architecture as string) === 'regenerative-isl' && (
        <p className="text-xs text-gray-500 mt-1">
          Regenerative ISL: full inter-satellite routing via optical mesh. Best latency + coverage.
        </p>
      )}
      <GatewayPicker
        value={p.gateways as string | null}
        onChange={(v) => set('gateways', v)}
        gateways={opts.gateways ?? []}
      />
    </div>
  )
}

function buildDefaults(mode: JobMode, opts: OptionsResponse): Record<string, unknown> {
  const comms   = opts.comms_payloads[0]   ?? 'vdes'
  const weather = opts.weather_scenarios[0] ?? 'clear'
  const loc     = opts.locations[0]         ?? 'panama_canal'
  const platform = opts.platforms[0]        ?? 'smallsat'
  const route   = opts.sea_routes[0]        ?? 'north_atlantic'
  switch (mode) {
    case 'heatmap':    return { ...defaultConstellation, ...multiShellDefaults, comms, platform, weather, res: 5, min_elev: 10, bidi: false, architecture: 'regenerative-isl', dual_hop: false, gateways: null }
    case 'heatmap-rf':  return { ...defaultConstellation, ...multiShellDefaults, comms, platform, weather, res: 5, min_elev: 10, bidi: false, architecture: 'regenerative-isl', dual_hop: false, gateways: null }
    case 'heatmap-time': return { ...defaultConstellation, ...multiShellDefaults, comms, platform, weather, res: 5, min_elev: 10, bidi: false, architecture: 'regenerative-isl', dual_hop: false, gateways: null }
    case 'maritime': return { ...defaultConstellation, ...multiShellDefaults, min_elev: 10, duration: 360, step: 2, vessels: 20, lanes: [], speed_kn: 14, seed: 42 }
    case 'throughput': return { ...defaultConstellation, ...multiShellDefaults, comms, platform, weather, res: 10, min_elev: 10, duration: 60, step: 10, bidi: false, demand: null, demand_config: null }
    case 'animate': return { ...defaultConstellation, ...multiShellDefaults, min_elev: 10, duration: 100, step: 1 }
    case 'sky':     return { ...defaultConstellation, ...multiShellDefaults, location: loc, coverage: false, comms, platform, weather, duration: 2, speed: 60, bidi: false, trails: false }
    case 'orbit':   return { ...defaultConstellation, ...multiShellDefaults, comms, platform, min_elev: 10, duration: 2, trails: true, map: true, beams: false, fill: false }
    case 'track':   return { ...defaultConstellation, duration: 2, map: true }
    case 'route':   return { ...defaultConstellation, ...multiShellDefaults, route, comms, platform, weather, duration: 24, speed: 12, min_elev: 10, bidi: false, trails: false }
    case 'latency': return { ...defaultConstellation, ...multiShellDefaults, from_location: loc, to_location: loc, duration: 60, step: 5, isl_range: 5000, switching_delay: 1.0, min_elev: 10, no_fiber: false, architecture: 'regenerative-isl', dual_hop: false, gateways: null }
    case 'report':  return { ...defaultConstellation, ...multiShellDefaults, comms, platform, reportRoutes: DEFAULT_REPORT_ROUTES }
    case 'batch':   return { ...defaultConstellation, ...multiShellDefaults, comms, platform, weather, res: 5, min_elev: 10 }
  }
}

// ── Main component ─────────────────────────────────────────────────────────────

const MODES: { value: JobMode; label: string }[] = [
  { value: 'heatmap',    label: 'Heatmap' },
  { value: 'heatmap-rf', label: 'RF Heatmap' },
  { value: 'heatmap-time', label: 'Revisit Time' },
  { value: 'animate',    label: 'Animation' },
  { value: 'throughput', label: 'Throughput' },
  { value: 'maritime',   label: 'Maritime' },
  { value: 'sky',        label: 'Sky' },
  { value: 'orbit',      label: 'Orbit' },
  { value: 'track',      label: 'Track' },
  { value: 'route',   label: 'Route' },
  { value: 'latency', label: 'Latency' },
  { value: 'report',  label: '📋 Report' },
]

export default function ConfigPanel() {
  const qc     = useQueryClient()
  const { data: opts, isLoading } = useQuery({ queryKey: ['options'], queryFn: fetchOptions })

  const [mode,   setMode]   = useState<JobMode>('heatmap')
  const [params, setParams] = useState<Record<string, unknown>>(defaultConstellation)
  const [error,  setError]  = useState('')
  const [showReportConfirm, setShowReportConfirm] = useState(false)
  const [consOpen, setConsOpen] = useState(true)

  useEffect(() => {
    if (!opts) return
    setParams(buildDefaults(mode, opts))
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [opts])

  useEffect(() => {
    if (!opts) return
    const kept = Object.fromEntries(
      ['sats', 'planes', 'altitude', 'phasing', 'inclination', 'sso', 'pattern', 'backend', 'comms', 'platform'].map((k) => [k, params[k]])
    )
    const defaults = buildDefaults(mode, opts)
    // Auto-force plotly for orbit + multi-shell views
    if (mode === 'orbit' && ((params.shells as any[])?.length > 0 || params.constellation)) {
      defaults.backend = 'plotly'
    }
    setParams({ ...defaults, ...kept })
    setError('')
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode])

  // Auto-switch to plotly backend when orbit + multi-shell is active
  useEffect(() => {
    if (mode === 'orbit') {
      const shells = (params.shells as ShellDef[]) ?? []
      const isMultiShell = !!(params.constellation as string) || shells.length > 0
      if (isMultiShell && params.backend === 'matplotlib') {
        setParams((p) => ({ ...p, backend: 'plotly' }))
      }
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, params.constellation, params.shells])

  const set: SetFn = (key, val) => setParams((p) => ({ ...p, [key]: val }))

  const combinedShells = (params.shells as ShellDef[]) ?? []
  const isMultiShell   = !!(params.constellation as string) || combinedShells.length > 0

  const mutation = useMutation({
    mutationFn: submitJob,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['jobs'] })
      setError('')
    },
    onError: (e: unknown) => {
      const msg = (e as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail ?? 'Submission failed.'
      setError(typeof msg === 'string' ? msg : JSON.stringify(msg))
    },
  })

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (mode === 'report') { setShowReportConfirm(true); return }
    const submitted = { ...params }
    if (typeof submitted.duration === 'number') {
      if (mode === 'orbit')                                        submitted.duration = Math.round(submitted.duration * 60)
      else if (mode === 'sky' || mode === 'track' || mode === 'route') submitted.duration = Math.round(submitted.duration * 3600)
    }
    if (mode === 'sky' && typeof submitted.coverage === 'boolean')
      submitted.coverage = submitted.coverage ? 'all' : null
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    mutation.mutate({ mode, ...submitted } as any)
  }

  if (isLoading || !opts) {
    return <div className="p-6 text-sm text-gray-500 animate-pulse">Loading options…</div>
  }

  // Constellation state (was in ConstellationPicker, now lives here)
  const knownConstellations: Record<string, MultiShellPreset> = opts.known_constellations ?? {}
  const presetKeys    = Object.keys(knownConstellations)
  const selectedConst = (params.constellation as string) || ''
  const selectedShells = (params.shells as ShellDef[]) ?? []
  const selectedNames  = new Set(selectedShells.map((s) => s.name ?? ''))

  // A preset may suggest its own payload (default_comms), but it must never
  // overwrite one the user already chose: that silently changed the radio
  // technology of the submitted job (reported as "Comms set to starlink_ku
  // but the run used vdes"). Only adopt the suggestion while comms is still
  // at the mode default.
  function adoptPresetComms(presetDefault?: string | null) {
    if (!presetDefault) return
    // opts is narrowed by the loading guard above, but TS does not keep that
    // narrowing inside a nested function -- by here it is always loaded.
    const defComms = (buildDefaults(mode, opts!).comms as string) ?? 'vdes'
    if (((params.comms as string) ?? defComms) === defComms) set('comms', presetDefault)
  }

  function toggleShell(name: string, preset: ConstellationPreset) {
    const current = (params.shells as ShellDef[]) ?? []
    if (selectedNames.has(name)) {
      const next = current.filter((s) => s.name !== name)
      set('shells', next.length > 0 ? next : null)
    } else {
      set('shells', [...current, { sats: preset.sats, planes: preset.planes, inclination: preset.inclination, altitude_km: preset.altitude, phasing: preset.phasing, name }])
      adoptPresetComms(preset.default_comms)
      if (preset.default_satellite_type) set('platform', preset.default_satellite_type)
    }
  }

  const modeLabel = MODES.find((m) => m.value === mode)?.label ?? mode

  return (
    <form onSubmit={handleSubmit} className="flex flex-col">

      {/* ── Mode tabs ─────────────────────────────────────────────────────── */}
      <div className="px-4 pt-4 pb-3 border-b border-gray-800">
        <p className="text-[10px] font-semibold text-gray-500 uppercase tracking-wider mb-2">Simulation mode</p>
        <div className="flex flex-wrap gap-1.5">
          {MODES.map((m) => (
            <button
              key={m.value}
              type="button"
              onClick={() => setMode(m.value)}
              className={`px-2.5 py-1 rounded-md text-xs font-medium transition-colors ${
                mode === m.value
                  ? 'bg-indigo-600 text-white'
                  : 'text-gray-400 bg-gray-800 hover:text-white hover:bg-gray-700'
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>
      </div>

      <div className="p-4 space-y-4">

        {/* ── Constellation ─────────────────────────────────────────────── */}
        <section className="rounded-xl border border-gray-800 overflow-hidden">
          <button
            type="button"
            onClick={() => setConsOpen((o) => !o)}
            className="w-full flex items-center justify-between px-3 py-2.5 bg-gray-900 hover:bg-gray-800 transition-colors"
          >
            <div className="flex items-center gap-2 min-w-0">
              <Sparkles className="w-3.5 h-3.5 text-indigo-400 flex-shrink-0" />
              <span className="text-xs font-semibold text-gray-300 uppercase tracking-wider">Constellation</span>
              {isMultiShell && (
                <span className="text-xs bg-violet-900/50 text-violet-300 border border-violet-700/40 px-2 py-0.5 rounded-full font-mono leading-none truncate max-w-[120px]">
                  {params.constellation ? params.constellation as string : `${combinedShells.length} shells`}
                </span>
              )}
            </div>
            <ChevronDown className={`w-4 h-4 text-gray-500 flex-shrink-0 transition-transform duration-150 ${consOpen ? '' : '-rotate-90'}`} />
          </button>

          {consOpen && (
            <div className="px-3 pb-3 pt-2.5 space-y-3">

              {/* Named multi-shell preset */}
              {presetKeys.length > 0 && (
                <Field label="Named constellation">
                  <div className="relative">
                    <select
                      className={selectCls + ' appearance-none pr-8'}
                      value={selectedConst}
                      onChange={(e) => {
                        const name = e.target.value
                        if (name) {
                          const preset = knownConstellations[name]
                          set('constellation', name)
                          set('constellation_name', name)
                          set('shells', preset?.shells ?? null)
                          adoptPresetComms(preset?.default_comms)
                          if (preset?.default_satellite_type) set('platform', preset.default_satellite_type)
                        } else {
                          set('constellation', null)
                          set('constellation_name', null)
                          set('shells', null)
                        }
                      }}
                    >
                      <option value="">— single shell —</option>
                      {presetKeys.map((name) => (
                        <option key={name} value={name}>
                          {name} · {knownConstellations[name].description}
                        </option>
                      ))}
                    </select>
                    <Sparkles className="absolute right-2 top-2 w-4 h-4 text-violet-400 pointer-events-none" />
                  </div>
                </Field>
              )}

              {/* Single-shell area (only shown when no named multi-shell selected) */}
              {!selectedConst && (
                <>
                  {/* Combine single-shell preset checkboxes */}
                  {Object.keys(opts.constellation_presets).length > 0 && (
                    <Field label="Combine presets">
                      <div className="space-y-1.5 mt-1 max-h-28 overflow-y-auto pr-1">
                        {Object.entries(opts.constellation_presets).map(([name, preset]) => (
                          <label key={name} className="flex items-center gap-2 cursor-pointer group">
                            <input
                              type="checkbox"
                              checked={selectedNames.has(name)}
                              onChange={() => toggleShell(name, preset)}
                              className="w-3.5 h-3.5 rounded accent-indigo-500 flex-shrink-0"
                            />
                            <span className="text-xs text-gray-300 group-hover:text-white leading-tight truncate">
                              {name}
                              <span className="ml-1 text-gray-500">{preset.sats}s·{preset.altitude}km</span>
                            </span>
                          </label>
                        ))}
                      </div>
                      {selectedShells.length > 0 && (
                        <div className="mt-2 space-y-2 border border-gray-700/50 rounded-lg p-2">
                          <p className="text-[10px] text-gray-500 uppercase tracking-wider">Custom shells ({selectedShells.length})</p>
                          {selectedShells.map((shell, idx) => (
                            <div key={idx} className="flex items-center gap-2 bg-gray-800/50 rounded px-2 py-1.5">
                              <span className="text-xs text-gray-300 w-20 truncate">{shell.name || `Shell ${idx+1}`}</span>
                              <span className="text-xs text-gray-500">{shell.sats}s {shell.planes}p {shell.altitude_km}km</span>
                              <span className="text-xs text-gray-500">{shell.inclination}°</span>
                              <span className="text-xs text-gray-500">F={shell.phasing}</span>
                              <input type="number" value={(shell as any).raan_offset_deg ?? 0} min={0} max={360} step={1}
                                onChange={(e) => {
                                  const updated = [...selectedShells]
                                  updated[idx] = { ...updated[idx], raan_offset_deg: parseFloat(e.target.value) || 0 }
                                  set('shells', updated)
                                }}
                                className="w-14 px-1 py-0.5 rounded bg-gray-900 border border-gray-700 text-xs text-white text-right" 
                                title="RAAN offset (°)"
                              />
                              <span className="text-[10px] text-gray-600 w-8">RAAN°</span>
                              <button type="button" onClick={() => {
                                const next = selectedShells.filter((_, i) => i !== idx)
                                set('shells', next.length > 0 ? next : null)
                              }}
                                className="text-xs text-red-400 hover:text-red-300 ml-auto px-1">
                                x
                              </button>
                            </div>
                          ))}
                          <button
                            type="button"
                            className="text-xs text-gray-500 hover:text-red-400 transition-colors"
                            onClick={() => { set('shells', null); set('constellation_name', null) }}
                          >
                            Clear all
                          </button>
                        </div>
                      )}
                    </Field>
                  )}

                  {/* Custom single-shell geometry (hidden while combined shells are active) */}
                  {!isMultiShell && (
                    <>
                      {/* Quick-fill from preset */}
                      <Field label="Quick-fill from preset">
                        <div className="relative">
                          <select
                            className={selectCls + ' appearance-none pr-8'}
                            value=""
                            onChange={(e) => {
                              const preset: ConstellationPreset | undefined = opts.constellation_presets[e.target.value]
                              if (preset) {
                                set('sats',        preset.sats)
                                set('planes',      preset.planes)
                                set('altitude',    preset.altitude)
                                set('inclination', preset.inclination)
                                set('phasing',     preset.phasing)
                                set('sso',         preset.sso)
                                set('pattern',     preset.pattern ?? 'delta')
                                adoptPresetComms(preset.default_comms)
                                if (preset.default_satellite_type) set('platform', preset.default_satellite_type)
                              }
                            }}
                          >
                            <option value="">— pick a preset —</option>
                            {Object.entries(opts.constellation_presets).map(([name, p]) => (
                              <option key={name} value={name} title={p.description}>
                                {name} ({p.sats}s · {p.altitude}km · {p.inclination}°)
                              </option>
                            ))}
                          </select>
                          <Sparkles className="absolute right-2 top-2 w-4 h-4 text-indigo-400 pointer-events-none" />
                        </div>
                      </Field>

                      {/* Geometry fields — 2-column grid */}
                      <div className="grid grid-cols-2 gap-3">
                        <NumberField label="Satellites" value={params.sats as number} min={1} max={10000} onChange={(v) => set('sats', v)} />
                        <NumberField label="Planes" value={params.planes as number} min={1} max={1000} onChange={(v) => set('planes', v)} />
                        <NumberField label="Altitude" hint="km" value={params.altitude as number} min={160} max={42000} step={10} onChange={(v) => set('altitude', v)} />
                        <NumberField label="Phasing" value={params.phasing as number} min={1} max={1000} onChange={(v) => set('phasing', v)} />
                        <NumberField label="RAAN offset" hint="°" value={(params.raan_offset_deg as number) ?? 0} min={0} max={360} step={1} onChange={(v) => set('raan_offset_deg', v)} />
                        <div>
                          {params.sso ? (
                            <Field label="Inclination">
                              <div className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-gray-800/50 border border-gray-700/50 text-sm text-gray-300">
                                {(() => {
                                  const alt = params.altitude as number
                                  const mu = 398600.4418, re = 6378.137, J2 = 0.00108263
                                  const a = re + alt
                                  const n = Math.sqrt(mu / (a ** 3))
                                  const cosI = -2 * 1.99106e-7 / (3 * n * J2 * (re / a) ** 2)
                                  const inc = (Math.acos(Math.max(-1, Math.min(1, cosI))) * 180) / Math.PI
                                  return <>{inc.toFixed(1)}°</>
                                })()}
                                <span className="ml-auto text-xs text-indigo-400">SSO</span>
                              </div>
                            </Field>
                          ) : (
                            <NumberField label="Inclination" hint="°" value={params.inclination as number} min={0} max={180} step={0.1} onChange={(v) => set('inclination', v)} />
                          )}
                        </div>
                        <div className="flex items-end pb-1">
                          <Toggle label="SSO" value={params.sso as boolean} onChange={(v) => set('sso', v)} />
                        </div>
                        <div>
                          <SelectField
                            label="Walker pattern"
                            value={(params.pattern as string) ?? 'delta'}
                            options={['delta', 'star']}
                            onChange={(v) => set('pattern', v)}
                          />
                        </div>
                        <div className="col-span-2">
                          <SelectField label="Backend" value={params.backend as string} options={opts.backends} onChange={(v) => set('backend', v)} />
                        </div>
                      {(mode === 'orbit' && isMultiShell) && (
                        <div className="flex items-start gap-2 px-3 py-2 rounded-lg bg-blue-900/30 border border-blue-700/50 mt-2">
                          <span className="text-blue-400 text-xs font-bold mt-0.5">i</span>
                          <p className="text-xs text-blue-300">
                            Backend auto-switched to <b>Plotly</b> for multi-shell orbit visualization.
                          </p>
                        </div>
                      )}
                      </div>
                    </>
                  )}
                </>
              )}
            </div>
          )}
        </section>

        {/* ── Mode params ───────────────────────────────────────────────── */}
        <section className="rounded-xl border border-gray-800 overflow-hidden">
          <div className="px-3 py-2.5 bg-gray-900 border-b border-gray-800">
            <span className="text-xs font-semibold text-gray-300 uppercase tracking-wider">{modeLabel}</span>
          </div>
          <div className="px-3 py-3">
            {(mode === 'heatmap' || mode === 'heatmap-rf' || mode === 'heatmap-time') && <HeatmapFields p={params} set={set} opts={opts} />}
            {mode === 'maritime' && <MaritimeFields p={params} set={set} opts={opts} />}
            {mode === 'throughput' && <ThroughputFields p={params} set={set} opts={opts} />}
            {mode === 'animate' && <AnimateFields    p={params} set={set} opts={opts} />}
            {mode === 'sky'     && <SkyFields        p={params} set={set} opts={opts} />}
            {mode === 'orbit'   && <OrbitFields      p={params} set={set} opts={opts} />}
            {mode === 'track'   && <TrackFields      p={params} set={set} opts={opts} />}
            {mode === 'route'   && <RouteFields      p={params} set={set} opts={opts} />}
            {mode === 'latency' && <LatencyFields    p={params} set={set} opts={opts} />}
            {mode === 'report'  && <FullReportFields p={params} set={set} opts={opts} />}
          </div>
        </section>

        {error && (
          <p className="text-xs text-red-400 bg-red-900/30 px-3 py-2 rounded-lg">{error}</p>
        )}

        <button
          type="submit"
          disabled={mutation.isPending}
          className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg
                     bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 disabled:cursor-not-allowed
                     font-medium text-sm text-white transition-colors"
        >
          {mode === 'report' ? <FileText className="w-4 h-4" /> : <Play className="w-4 h-4" />}
          {mode === 'report' ? 'Generate Full Report' : mutation.isPending ? 'Submitting…' : 'Run simulation'}
        </button>
      </div>

      {showReportConfirm && opts && (
        <ReportConfirmModal
          params={params}
          opts={opts}
          onClose={() => setShowReportConfirm(false)}
        />
      )}
    </form>
  )
}