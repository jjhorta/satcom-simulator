import { lazy, Suspense } from 'react'
import { useLocation } from 'react-router-dom'
import { ArrowLeftRight, Bot, Maximize2, Minimize2, PanelRight, X } from 'lucide-react'
import { useAuthStore } from '../store/authStore'
import { useCarlUi, type CarlSide, type CarlSize } from '../store/carlUiStore'

const CopilotChat = lazy(() => import('./CopilotChat'))

// Pages where the bubble must not appear (public / auth screens, and the
// dedicated /carl page which already shows the chat full-page).
const HIDDEN_ON = ['/login', '/register', '/forgot-password', '/reset-password', '/shared', '/carl']

const SIZES: { value: CarlSize; label: string; Icon: typeof Bot }[] = [
  { value: 'small', label: 'Small window', Icon: Minimize2 },
  { value: 'half',  label: 'Half screen',  Icon: PanelRight },
  { value: 'full',  label: 'Full screen',  Icon: Maximize2 },
]

// small: floating card, the page stays visible and usable behind it
// half : right half of the viewport (full width on narrow screens)
// full : whole viewport
// `side` only matters for small and half; full screen covers everything.
const PANEL = (size: CarlSize, side: CarlSide): string => {
  const right = side === 'right'
  switch (size) {
    case 'small': return `bottom-24 ${right ? 'right-4' : 'left-4'} w-[min(26rem,calc(100vw-2rem))] h-[min(40rem,calc(100vh-8rem))] rounded-2xl`
    case 'half':  return `top-0 ${right ? 'right-0 md:border-l' : 'left-0 md:border-r'} h-screen w-full md:w-1/2`
    default:      return 'inset-0'
  }
}

export default function CarlOverlay() {
  const token = useAuthStore((s) => s.token)
  const { pathname } = useLocation()
  const { open, size, side, everOpened, toggleCarl, closeCarl, setSize, toggleSide } = useCarlUi()

  if (!token || HIDDEN_ON.some((p) => pathname === p || pathname.startsWith(p + '/'))) return null

  return (
    <>
      {everOpened && (
        // Kept mounted (just hidden) after the first open so a streaming answer survives closing the window.
        <div role="dialog" aria-label="CARL assistant" aria-hidden={!open}
          className={`fixed z-[45] flex flex-col bg-gray-950 border border-gray-700 shadow-2xl overflow-hidden ${PANEL(size, side)} ${open ? '' : 'hidden'}`}>
          <header className="flex items-center gap-2 px-3 py-2 bg-gray-900 border-b border-gray-800 flex-shrink-0">
            <Bot className="w-4 h-4 text-purple-400" />
            <span className="text-sm font-semibold text-white">CARL</span>
            <span className="hidden sm:inline text-xs text-gray-500 truncate">Constellation AI Reasoning Layer</span>
            <div className="ml-auto flex items-center gap-1">
              {size !== 'full' && (
                <button type="button" onClick={toggleSide}
                  title={side === 'right' ? 'Move CARL to the left' : 'Move CARL to the right'}
                  aria-label={side === 'right' ? 'Move CARL to the left' : 'Move CARL to the right'}
                  className="p-1.5 mr-1 rounded text-gray-400 hover:text-white hover:bg-gray-800 transition-colors">
                  <ArrowLeftRight className="w-3.5 h-3.5" />
                </button>
              )}
              {SIZES.map(({ value, label, Icon }) => (
                <button key={value} type="button" title={label} aria-label={label} aria-pressed={size === value}
                  onClick={() => setSize(value)}
                  className={`p-1.5 rounded transition-colors ${size === value
                    ? 'bg-indigo-600 text-white' : 'text-gray-400 hover:text-white hover:bg-gray-800'}`}>
                  <Icon className="w-3.5 h-3.5" />
                </button>
              ))}
              <button type="button" title="Close" aria-label="Close CARL" onClick={closeCarl}
                className="ml-1 p-1.5 rounded text-gray-400 hover:text-white hover:bg-gray-800 transition-colors">
                <X className="w-4 h-4" />
              </button>
            </div>
          </header>
          <div className="flex-1 min-h-0 relative">
            <Suspense fallback={<div className="p-6 text-sm text-gray-500">Loading CARL…</div>}>
              <CopilotChat compact={size === 'small'} />
            </Suspense>
          </div>
        </div>
      )}

      {(!open || size === 'small') && (
      <button type="button" onClick={toggleCarl} aria-label={open ? 'Hide CARL' : 'Open CARL'}
        title={open ? 'Hide CARL' : 'Ask CARL'}
        className={`fixed bottom-4 ${side === 'right' ? 'right-4' : 'left-4'} z-[45] flex items-center gap-2 rounded-full pl-3 pr-4 py-3 text-sm font-semibold text-white shadow-xl shadow-black/40 transition-colors ${
          open ? 'bg-gray-700 hover:bg-gray-600' : 'bg-indigo-600 hover:bg-indigo-500'}`}>
        <Bot className="w-5 h-5" />
        CARL
      </button>
      )}
    </>
  )
}
