"""CARL tool definitions — JSON schemas for LLM function calling."""
from __future__ import annotations

from typing import Any

# ── Tool schemas (OpenAI function-calling format) ─────────────────────────────

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "submit_simulation",
            "description": (
                "Run a constellation simulation job. Modes: heatmap (coverage %), "
                "heatmap-rf (RF link budget availability), heatmap-time (revisit/gap times), "
                "orbit (3D view), track (ground track), route (sea/arctic route coverage), "
                "latency (end-to-end RTT vs fiber), sky (sky view from a location), "
                "throughput (IP throughput per beam + optional demand overlay), "
                "maritime (per-vessel connectivity of a synthetic fleet), "
                "animate (satellite footprint frames for browser playback). "
                "Returns job_id — poll get_job_status for completion."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "mode": {
                        "type": "string",
                        "enum": ["heatmap", "heatmap-rf", "heatmap-time", "animate",
                                 "throughput", "maritime", "sky", "orbit", "track",
                                 "route", "latency"],
                        "description": "Simulation mode",
                    },
                    "sats": {"type": "integer", "description": "Number of satellites"},
                    "planes": {"type": "integer", "description": "Number of orbital planes"},
                    "inclination": {"type": "number", "description": "Orbital inclination in degrees"},
                    "altitude": {"type": "number", "description": "Orbit altitude in km"},
                    "phasing": {"type": "integer", "description": "Walker phasing factor (default: 1)"},
                    "comms": {
                        "type": "string",
                        "enum": ["ais", "vdes", "mss", "starlink_ku", "gsm", "lte", "5g"],
                        "description": "Communications payload type",
                    },
                    "weather": {
                        "type": "string",
                        "enum": ["clear", "smoke", "drizzle", "rain", "storm", "tropical"],
                        "description": "Weather scenario for RF link budget",
                    },
                    "res": {"type": "number", "description": "Grid resolution in degrees (default: 5)"},
                    "min_elev": {"type": "number", "description": "Minimum elevation angle in degrees (default: 10)"},
                    "bidi": {"type": "boolean", "description": "Bidirectional link calculation"},
                    "route": {
                        "type": "string",
                        "description": "Sea/arctic route name (e.g. titan_corridor, silk_vein, "
                                       "borealis_run). REQUIRED when mode=route.",
                    },
                    "location": {"type": "string", "description": "Sky-view location name or lat,lon (mode=sky)"},
                    "coverage": {
                        "type": "string",
                        "enum": ["sea", "arctic", "both", "all"],
                        "description": "Coverage mode for sky view (mode=sky)",
                    },
                    "duration": {
                        "type": "integer",
                        "description": "Simulation length. MINUTES for orbit, latency, throughput, "
                                       "maritime, animate and heatmap-time; SECONDS for sky, track "
                                       "and route (the UI enters hours and multiplies by 3600).",
                    },
                    "step": {
                        "type": "integer",
                        "description": "Snapshot interval in minutes (latency, throughput, maritime, animate)",
                    },
                    "speed": {
                        "type": "number",
                        "description": "sky: seconds per animation frame; route: vessel speed in knots",
                    },
                    "architecture": {
                        "type": "string",
                        "enum": ["bentpipe", "regenerative-isl", "store-forward"],
                        "description": "Link architecture (heatmap, heatmap-rf, heatmap-time, latency)",
                    },
                    "dual_hop": {
                        "type": "boolean",
                        "description": "Require user link AND feeder link (heatmap family)",
                    },
                    "gateways": {
                        "type": "string",
                        "description": 'Semicolon-separated feeder gateways, e.g. "38.8,-9.38;32.63,-16.9"',
                    },
                    "demand": {
                        "type": "string",
                        "enum": ["rural", "urban", "maritime", "aviation", "mixed"],
                        "description": "Demand profile; adds demand_*.csv/json (mode=throughput)",
                    },
                    "demand_config": {
                        "type": "string",
                        "description": 'JSON string overriding the profile: {"terminals_per_km2":100,'
                                       '"bandwidth_per_terminal_mbps":0.5,"exclusion_zones":[[lat,lon,km]]}',
                    },
                    "vessels": {"type": "integer", "description": "Fleet size (mode=maritime)"},
                    "lanes": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Shipping lanes for the fleet (mode=maritime), e.g. "
                                       '["titan_corridor","silk_vein"]; empty = all sea routes',
                    },
                    "speed_kn": {"type": "number", "description": "Vessel speed in knots (mode=maritime)"},
                    "seed": {"type": "integer", "description": "Random seed for fleet placement (mode=maritime)"},
                    "sso": {"type": "boolean", "description": "Use sun-synchronous inclination instead of --inclination"},
                    "constellation": {
                        "type": "string",
                        "description": "Named multi-shell preset (e.g. iridium_next, lusospace_vdes); "
                                       "overrides sats/planes/inclination/altitude",
                    },
                    "constellation_name": {"type": "string", "description": "Display label for a multi-shell run"},
                    "max_sats": {"type": "integer", "description": "Cap satellites when using a preset (default 250)"},
                    "shells": {
                        "type": "array",
                        "description": "Custom multi-shell definition; each item: "
                                       '{"sats":66,"planes":6,"inclination":86.4,"altitude_km":780,'
                                       '"phasing":1,"name":"..."}. Overrides sats/planes.',
                        "items": {
                            "type": "object",
                            "properties": {
                                "sats": {"type": "integer"},
                                "planes": {"type": "integer"},
                                "inclination": {"type": "number"},
                                "altitude_km": {"type": "number"},
                                "phasing": {"type": "integer"},
                                "name": {"type": "string"},
                            },
                            "required": ["sats", "planes", "inclination", "altitude_km"],
                        },
                    },
                    "from_location": {"type": "string", "description": "Latency source: lat,lon or location name"},
                    "to_location": {"type": "string", "description": "Latency destination: lat,lon or location name"},
                    "isl_range": {"type": "number", "description": "Max ISL range in km (mode=latency)"},
                    "switching_delay": {"type": "number", "description": "Per-hop switching delay ms (mode=latency)"},
                    "no_fiber": {"type": "boolean", "description": "Exclude the fiber baseline (mode=latency)"},
                },
                "required": ["mode"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_batch_sweep",
            "description": "Run a parametric sweep over multiple Walker configurations. Useful for comparing many designs overnight.",
            "parameters": {
                "type": "object",
                "properties": {
                    "mode": {
                        "type": "string",
                        "enum": ["heatmap", "heatmap-rf"],
                        "description": "Simulation mode for each combo",
                    },
                    "sweep_params": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "param": {
                                    "type": "string",
                                    "enum": ["sats", "planes", "inclination", "altitude", "phasing", "weather"],
                                },
                                "values": {
                                    "type": "array",
                                    "items": {"type": "number"},
                                    "description": "Values to sweep",
                                },
                            },
                            "required": ["param", "values"],
                        },
                    },
                    "comms": {"type": "string", "description": "Communications payload"},
                },
                "required": ["mode", "sweep_params"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_job_status",
            "description": "Get the current status and output files of a simulation job. Returns status (queued/running/completed/failed), files list, and error if any.",
            "parameters": {
                "type": "object",
                "properties": {
                    "job_id": {"type": "string", "description": "The job UUID"},
                },
                "required": ["job_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_csv_data",
            "description": "Read a simulation CSV file as structured JSON data. Use this to analyze heatmap coverage, route waypoints, or latency results programmatically.",
            "parameters": {
                "type": "object",
                "properties": {
                    "job_id": {"type": "string", "description": "The job UUID"},
                    "filename": {"type": "string", "description": "CSV filename (e.g. heatmap_vdes_walker_53_12_6.csv)"},
                },
                "required": ["job_id", "filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_simulation_options",
            "description": "List all available simulation options: comms payloads, weather scenarios, locations, routes, platforms, backends, and known constellation presets.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "upload_file",
            "description": "Upload a CSV or GeoJSON file for analysis. Provide the file content as text. Returns a file_id you can reference in read_csv_data.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Original filename"},
                    "content": {"type": "string", "description": "File content as text"},
                },
                "required": ["filename", "content"],
            },
        },
    },
]
