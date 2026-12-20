// ── Auth ───────────────────────────────────────────────────────────────────────
export interface LoginRequest { username: string; password: string }
export interface TokenResponse {
  access_token: string
  token_type:   string
  user?:        UserInfo
  twofa_pending?: boolean
  temp_token?:    string
}

// ── RBAC ──────────────────────────────────────────────────────────────────────
export type UserRole = 'admin' | 'team_manager' | 'creator' | 'viewer' | 'demo'

export interface UserInfo {
  id:                   number
  email:                string
  username:             string
  role:                 UserRole
  tier?:                string
  org_id?:              number | null
  org_name?:            string | null
  is_active?:           boolean
  created_at?:          string
  last_login_at?:       string
  jobs_used_this_month?: number
  demo_expires_at?:     string | null
  demo_jobs_remaining?: number | null
}

export interface OrgInfo {
  id:                number
  name:              string
  slug:              string
  owner_id:          number
  max_members:       number
  subscription_tier: string
  created_at?:       string
  members?:          UserInfo[]
}

export interface InvitationInfo {
  id:          number
  org_id:      number
  email:       string
  role:        UserRole
  token:       string
  expires_at:  string
  accepted_at: string | null
  created_at:  string
  link?:       string
}

export interface RegisterRequest {
  email:     string
  password:  string
  org_name?: string
  role?:     'creator' | 'demo'
}

// ── Options (from GET /api/options) ──────────────────────────────────────────
export interface ConstellationPreset {
  sats:                  number
  planes:                number
  altitude:              number
  inclination:           number
  phasing:               number
  sso:                   boolean
  pattern?:              'delta' | 'star'
  description:           string
  default_comms?:        string
  default_satellite_type?: string
}

export interface ShellDef {
  sats:             number
  planes:           number
  inclination:      number
  altitude_km:      number
  phasing:          number
  raan_offset_deg?: number
  name?:            string
}

export interface MultiShellPreset {
  shells:                  ShellDef[]
  description:             string
  default_comms?:          string
  default_satellite_type?: string
}

export interface MultiShellGroupEntry {
  shells:                  ShellDef[]
  description:             string
  builtin:                 boolean
  default_comms?:          string
  default_satellite_type?: string
}

export type MultiShellGroupRecord = Record<string, MultiShellGroupEntry>

export interface GatewayDef {
  id:        string
  name:      string
  latitude:  number
  longitude: number
  tags:      string[]
}

export interface OptionsResponse {
  locations:              string[]
  comms_payloads:         string[]
  weather_scenarios:      string[]
  sea_routes:             string[]
  arctic_routes:          string[]
  platforms:              string[]
  backends:               string[]
  constellation_presets:  Record<string, ConstellationPreset>
  known_constellations:   Record<string, MultiShellPreset>
  gateways:               GatewayDef[]
}

// ── Job models ─────────────────────────────────────────────────────────────────
export type JobMode = 'heatmap' | 'heatmap-rf' | 'heatmap-time' | 'animate' | 'throughput' | 'maritime' | 'sky' | 'orbit' | 'track' | 'route' | 'latency' | 'batch' | 'report'
export type JobStatusValue = 'queued' | 'running' | 'completed' | 'failed'

export interface JobFile {
  name:       string
  type:       string
  url:        string
  size_bytes: number
}

export interface JobStatus {
  job_id:       string
  mode:         JobMode
  status:       JobStatusValue
  created_at:   string
  started_at?:  string
  completed_at?: string
  error?:       string
  params:       Record<string, unknown>
  files:        JobFile[]
  log_tail?:    string
  title?:       string
  description?: string
  tags:         string[]
  user_id?:     number | null
  org_id?:      number | null
  username?:    string | null
}

export interface JobListItem {
  job_id:     string
  mode:       JobMode
  status:     JobStatusValue
  created_at: string
  title?:     string
  tags:       string[]
  user_id?:   number | null
  org_id?:    number | null
  username?:  string | null
}

// ── Request bodies ─────────────────────────────────────────────────────────────
// Base constellation geometry (mirrors ConstellationParams in models.py)
export interface ConstellationParams {
  sats:        number
  planes:      number
  altitude:    number
  phasing:     number
  inclination: number
  sso:         boolean
  /** Walker pattern: 'star' = RAAN over 180 deg (near-polar), 'delta' = 360 deg.
   *  Optional because the API defaults to 'delta'. */
  pattern?:    'delta' | 'star'
  backend:     'matplotlib' | 'plotly' | 'bokeh'
}

export interface HeatmapRequest extends ConstellationParams {
  comms:               string
  weather:             string
  res:                 number
  min_elev:            number
  bidi:                boolean
  constellation?:      string | null
  constellation_name?: string | null
  shells?:             ShellDef[] | null
  max_sats:            number
}

export interface HeatmapRfRequest extends ConstellationParams {
  comms:               string
  weather:             string
  res:                 number
  min_elev:            number
  bidi:                boolean
  constellation?:      string | null
  constellation_name?: string | null
  shells?:             ShellDef[] | null
  max_sats:            number
}

export interface HeatmapTimeRequest extends HeatmapRfRequest {
  architecture?: 'bentpipe' | 'regenerative-isl' | 'store-forward'
  dual_hop?:     boolean
  gateways?:     string | null
}

export interface SkyRequest extends ConstellationParams {
  location:            string
  coverage:            boolean
  comms:               string
  weather:             string
  bidi:                boolean
  duration:            number
  speed:               number
  trails:              boolean
  constellation?:      string | null
  constellation_name?: string | null
  shells?:             ShellDef[] | null
  max_sats:            number
}

export interface OrbitRequest extends ConstellationParams {
  comms:               string
  platform:            string
  trails:              boolean
  map:                 boolean
  beams:               boolean
  fill:                boolean
  min_elev:            number
  duration:            number
  constellation?:      string | null
  constellation_name?: string | null
  shells?:             ShellDef[] | null
  max_sats:            number
}

export interface TrackRequest extends ConstellationParams {
  duration: number
  map:      boolean
}

export interface RouteRequest extends ConstellationParams {
  route:               string
  comms:               string
  weather:             string
  bidi:                boolean
  duration:            number
  speed:               number
  min_elev:            number
  trails:              boolean
  constellation?:      string | null
  constellation_name?: string | null
  shells?:             ShellDef[] | null
  max_sats:            number
}

export interface MaritimeRequest extends ConstellationParams {
  min_elev:            number
  duration:            number
  step:                number
  vessels:             number
  lanes?:              string[] | null
  speed_kn:            number
  seed:                number
  constellation?:      string | null
  constellation_name?: string | null
  shells?:             ShellDef[] | null
  max_sats:            number
}

export interface ThroughputRequest extends ConstellationParams {
  comms:               string
  weather:             string
  res:                 number
  min_elev:            number
  duration:            number
  step:                number
  bidi:                boolean
  constellation?:      string | null
  constellation_name?: string | null
  shells?:             ShellDef[] | null
  max_sats:            number
  demand?:             string | null
  demand_config?:      string | null
}

export interface AnimateRequest extends ConstellationParams {
  min_elev:            number
  duration:            number
  step:                number
  constellation?:      string | null
  constellation_name?: string | null
  shells?:             ShellDef[] | null
  max_sats:            number
}

export interface LatencyRequest extends ConstellationParams {
  from_location:       string
  to_location:         string
  duration:            number
  step:                number
  isl_range:           number
  switching_delay:     number
  min_elev:            number
  no_fiber:            boolean
  constellation?:      string | null
  constellation_name?: string | null
  shells?:             ShellDef[] | null
  max_sats:            number
}

export type JobRequest =
  | { mode: 'heatmap';    params: HeatmapRequest }
  | { mode: 'heatmap-rf'; params: HeatmapRfRequest }
  | { mode: 'heatmap-time'; params: HeatmapTimeRequest }
  | { mode: 'animate';    params: AnimateRequest }
  | { mode: 'throughput'; params: ThroughputRequest }
  | { mode: 'maritime';   params: MaritimeRequest }
  | { mode: 'sky';        params: SkyRequest }
  | { mode: 'orbit';      params: OrbitRequest }
  | { mode: 'track';      params: TrackRequest }
  | { mode: 'route';      params: RouteRequest }
  | { mode: 'latency';    params: LatencyRequest }

// ── Full Report ────────────────────────────────────────────────────────────────
export interface ReportJobMap {
  heatmap:   string | null
  heatmapRf: string | null
  orbit:     string | null
  routes:    Record<string, string>   // routeName → jobId
}

export interface ReportState {
  reportId:       string
  label:          string            // constellation name or 'custom'
  title?:         string            // user-editable display name
  tags?:          string[]
  notes?:         string
  shareToken?:    string            // opaque token for public sharing
  createdAt:      string
  params:         Record<string, unknown>  // constellation params used for all sub-jobs
  selectedRoutes: string[]
  jobs:           ReportJobMap
  aiInsights?:    string
}

// ── Heatmap CSV row (from GET /api/jobs/:id/csv/:filename) ────────────────────
export interface HeatmapRow {
  latitude:         number
  longitude:        number
  availability_pct: number
  [key: string]:    number | string
}

// ── Batch Sweep Types ────────────────────────────────────────────────────────
export interface SweepParamDef {
  param: 'sats' | 'planes' | 'inclination' | 'altitude' | 'phasing' | 'weather';
  values: (number | string)[];
}

export interface SweepResultEntry {
  label: string;
  params: Record<string, number>;
  success: boolean;
  heatmap_png?: string;
  metrics?: {
    mean_coverage_pct: number;
    max_coverage_pct: number;
    min_coverage_pct: number;
    coverage_above_90_pct: number;
    coverage_above_50_pct: number;
  };
}

export interface SweepFormState {
  mode: 'heatmap' | 'coverage';
  comms: string;
  weather: string;
  minElev: number;
  resolution: number;
  sweepParams: SweepParamDef[];
}