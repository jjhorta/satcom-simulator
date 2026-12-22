import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import { LogOut, Satellite, HelpCircle, Settings, ShieldAlert, Users, CreditCard, Sparkles, Bot, BarChart3, Globe, Anchor } from 'lucide-react'
import { useAuthStore }  from '../store/authStore'
import { useReportStore } from '../store/reportStore'
import { useCarlUi }      from '../store/carlUiStore'
import { useAiStore }    from '../store/aiStore'
import { fetchAiConfig, fetchReports } from '../api/client'
import ConfigPanel      from '../components/ConfigPanel'
import JobList          from '../components/JobList'
import ReportList       from '../components/ReportList'
import JobDetail        from '../components/JobDetail'
import FullReportViewer from '../components/viewers/FullReportViewer'
import RoleBadge        from '../components/RoleBadge'

export default function DashboardPage() {
  const logout      = useAuthStore((s) => s.logout)
  const openCarl    = useCarlUi((s) => s.openCarl)
  const role        = useAuthStore((s) => s.role)
  const user        = useAuthStore((s) => s.user)
  const reports     = useReportStore((s) => s.reports)
  const viewingId   = useReportStore((s) => s.viewingId)
  const loadReports = useReportStore((s) => s.loadReports)
  const aiStore     = useAiStore()
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null)
  const [expanded,      setExpanded]      = useState(false)
  const [activeTab,     setActiveTab]     = useState<'simulations' | 'reports'>('simulations')

  // On login: load AI config + reports from server
  useEffect(() => {
    fetchAiConfig().then((cfg) => {
      aiStore.setStatus({
        keyIsSet:     cfg.key_is_set,
        maskedKey:    cfg.masked_key,
        model:        cfg.model,
        baseUrl:      cfg.base_url,
        systemPrompt: cfg.system_prompt,
      })
    }).catch(() => {})

    fetchReports().then(loadReports).catch(() => {})
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Switch to Reports tab whenever a report is opened (new or existing)
  useEffect(() => {
    if (viewingId !== null) setActiveTab('reports')
  }, [viewingId])

  function handleClose() {
    setSelectedJobId(null)
    setExpanded(false)
  }

  return (
    <div className="min-h-screen flex flex-col">
      {/* ── Top bar ──────────────────────────────────────────────────────── */}
      <header className="flex items-center justify-between px-6 py-3 bg-gray-900 border-b border-gray-800">
        <div className="flex items-center gap-2">
          <Satellite className="w-5 h-5 text-indigo-400" />
          <span className="font-semibold text-white">Constellation Simulator</span>
          {role && <RoleBadge role={role} className="hidden sm:inline-flex" />}
        </div>
        <div className="flex items-center gap-3">
          {role === 'admin' && (
            <Link to="/admin"
              className="flex items-center gap-1.5 text-sm text-purple-400 hover:text-white transition-colors">
              <ShieldAlert className="w-4 h-4" />
              Admin
            </Link>
          )}
          {(role === 'admin' || role === 'team_manager') && (
            <Link to="/team"
              className="flex items-center gap-1.5 text-sm text-gray-400 hover:text-white transition-colors">
              <Users className="w-4 h-4" />
              Team
            </Link>
          )}
          <Link to="/billing"
            className="flex items-center gap-1.5 text-sm text-gray-400 hover:text-white transition-colors">
            <CreditCard className="w-4 h-4" />
            Billing
          </Link>
          <Link to="/batch"
            className="flex items-center gap-1.5 text-sm text-indigo-400 hover:text-indigo-300 transition-colors">
            <Sparkles className="w-4 h-4" />
            Batch Sweep
          </Link>
          <button type="button" onClick={openCarl}
            className="flex items-center gap-1.5 text-sm text-purple-400 hover:text-purple-300 transition-colors">
            <Bot className="w-4 h-4" />
            CARL
          </button>
          <Link to="/demand"
            className="flex items-center gap-1.5 text-sm text-emerald-400 hover:text-emerald-300 transition-colors">
            <BarChart3 className="w-4 h-4" />
            Demand
          </Link>
          <Link to="/shapes"
            className="flex items-center gap-1.5 text-sm text-amber-400 hover:text-amber-300 transition-colors">
            <Globe className="w-4 h-4" />
            Shapes
          </Link>
          <Link to="/maritime"
            className="flex items-center gap-1.5 text-sm text-blue-400 hover:text-blue-300 transition-colors">
            <Anchor className="w-4 h-4" />
            Maritime
          </Link>
          <Link
            to="/settings"
            className="flex items-center gap-1.5 text-sm text-gray-400 hover:text-white transition-colors"
          >
            <Settings className="w-4 h-4" />
            Settings
          </Link>
          <Link
            to="/help"
            className="flex items-center gap-1.5 text-sm text-gray-400 hover:text-white transition-colors"
          >
            <HelpCircle className="w-4 h-4" />
            Help
          </Link>
          <button
            onClick={logout}
            className="flex items-center gap-1.5 text-sm text-gray-400 hover:text-white transition-colors"
          >
            <LogOut className="w-4 h-4" />
            Sign out
          </button>
        </div>
      </header>

      {/* Demo warning banner */}
      {role === 'demo' && user && (
        <div className="bg-amber-900/40 border-b border-amber-700/50 px-6 py-2 flex items-center gap-3 text-sm">
          <span className="text-amber-300 font-medium">Demo account</span>
          <span className="text-amber-400/80">
            {user.demo_jobs_remaining !== null && user.demo_jobs_remaining !== undefined
              ? `${user.demo_jobs_remaining} simulation${user.demo_jobs_remaining !== 1 ? 's' : ''} remaining`
              : ''}
            {user.role === 'demo' && user.demo_expires_at ? (
              <span className="text-xs text-yellow-400">
                · Demo expires {new Date(user.demo_expires_at).toLocaleDateString()}
              </span>
            ) : user.role === 'viewer' ? (
              <span className="text-xs text-yellow-500">
                · Free tier — upgrade for full access
                <a href="/billing" className="text-indigo-400 hover:text-indigo-300 ml-1 underline">Upgrade</a>
              </span>
            ) : null}
            {user.demo_expires_at
              ? ` · Expires ${new Date(user.demo_expires_at).toLocaleDateString()}`
              : ''}
          </span>
          <Link to="/register" className="ml-auto text-amber-300 hover:text-amber-100 underline text-xs">
            Upgrade →
          </Link>
        </div>
      )}

      {/* ── Main layout ──────────────────────────────────────────────────── */}
      <div className="flex flex-1 overflow-hidden">
        {/* Config panel — hidden when detail is expanded */}
        <aside className={`w-80 flex-shrink-0 border-r border-gray-800 overflow-y-auto bg-gray-900 ${expanded ? 'hidden' : ''}`}>
          <ConfigPanel />
        </aside>

        {/* Job list / Report list — hidden when detail is expanded */}
        <main className={`flex-1 overflow-y-auto p-6 flex flex-col ${expanded ? 'hidden' : ''}`}>
          {/* Tab bar */}
          <div className="flex gap-1 mb-5 flex-shrink-0">
            {(['simulations', 'reports'] as const).map((tab) => (
              <button
                key={tab}
                onClick={() => setActiveTab(tab)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium transition-colors ${
                  activeTab === tab
                    ? 'bg-indigo-600 text-white'
                    : 'text-gray-400 hover:text-white hover:bg-gray-800'
                }`}
              >
                {tab === 'simulations' ? 'Simulations' : 'Reports'}
                {tab === 'reports' && reports.length > 0 && (
                  <span className="ml-0.5 bg-indigo-400/30 text-indigo-300 text-xs rounded-full px-1.5 py-0">
                    {reports.length}
                  </span>
                )}
              </button>
            ))}
          </div>

          {/* Content */}
          {activeTab === 'simulations' ? (
            <JobList onSelectJob={setSelectedJobId} selectedJobId={selectedJobId} />
          ) : (
            <ReportList />
          )}
        </main>

        {/* Job detail — full width when expanded */}
        {selectedJobId && (
          <aside className={`flex-shrink-0 border-l border-gray-800 overflow-y-auto bg-gray-900 ${expanded ? 'flex-1 w-full' : 'w-[560px]'}`}>
            <JobDetail
              jobId={selectedJobId}
              onClose={handleClose}
              expanded={expanded}
              onToggleExpand={() => setExpanded((e) => !e)}
            />
          </aside>
        )}
      </div>

      {/* Full report viewer — overlays the entire viewport */}
      {viewingId && <FullReportViewer />}
    </div>
  )
}
