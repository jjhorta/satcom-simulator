import { useEffect, useRef, useState } from 'react'
import { Download, FileText, FileDown, Loader2 } from 'lucide-react'
import { exportCarlChat, type CarlExportFormat } from '../api/client'

/** Per-chat download button: Markdown or PDF of the full history. */
export default function ChatDownloadMenu({
  chatId, className = '', align = 'right',
}: { chatId: string; className?: string; align?: 'left' | 'right' }) {
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState<CarlExportFormat | null>(null)
  const [error, setError] = useState('')
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const away = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false) }
    document.addEventListener('mousedown', away)
    return () => document.removeEventListener('mousedown', away)
  }, [open])

  const download = async (format: CarlExportFormat) => {
    setBusy(format); setError('')
    try {
      const { blob, filename } = await exportCarlChat(chatId, format)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url; a.download = filename
      document.body.appendChild(a); a.click(); a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 10_000)
      setOpen(false)
    } catch {
      setError('Download failed')
    } finally {
      setBusy(null)
    }
  }

  return (
    <div ref={ref} className={`relative ${className}`} onClick={(e) => e.stopPropagation()}>
      <button type="button" title="Download this chat" aria-label="Download this chat"
        onClick={() => { setOpen((o) => !o); setError('') }}
        className="p-1 rounded text-gray-500 hover:text-white hover:bg-gray-700 transition-colors">
        <Download className="w-3.5 h-3.5" />
      </button>
      {open && (
        <div className={`absolute z-30 mt-1 w-44 rounded-lg border border-gray-700 bg-gray-900 shadow-xl py-1 text-xs ${align === 'right' ? 'right-0' : 'left-0'}`}>
          {([['md', 'Markdown (.md)', FileText], ['pdf', 'PDF (.pdf)', FileDown]] as const).map(([fmt, label, Icon]) => (
            <button key={fmt} type="button" disabled={busy !== null} onClick={() => download(fmt)}
              className="w-full flex items-center gap-2 px-3 py-2 text-left text-gray-300 hover:bg-gray-800 hover:text-white disabled:opacity-60">
              {busy === fmt ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Icon className="w-3.5 h-3.5" />}
              {label}
            </button>
          ))}
          {error && <p className="px-3 py-1 text-red-400">{error}</p>}
        </div>
      )}
    </div>
  )
}
