import { create } from 'zustand'
import { persist } from 'zustand/middleware'

/** small = floating card on the right, half = right half of the screen, full = whole screen */
export type CarlSize = 'small' | 'half' | 'full'
/** Which edge the window (and its bubble) sits on, so it can be moved off the data the user is reading. */
export type CarlSide = 'left' | 'right'

interface CarlUiState {
  open: boolean
  size: CarlSize
  side: CarlSide
  /** CopilotChat stays mounted once opened, so closing the window does not abort a streaming answer. */
  everOpened: boolean
  openCarl: () => void
  closeCarl: () => void
  toggleCarl: () => void
  setSize: (s: CarlSize) => void
  setSide: (s: CarlSide) => void
  toggleSide: () => void
}

export const useCarlUi = create<CarlUiState>()(
  persist(
    (set) => ({
      open: false,
      size: 'small',
      side: 'right',
      everOpened: false,
      openCarl: () => set({ open: true, everOpened: true }),
      closeCarl: () => set({ open: false }),
      toggleCarl: () => set((s) => ({ open: !s.open, everOpened: true })),
      setSize: (size) => set({ size }),
      setSide: (side) => set({ side }),
      toggleSide: () => set((s) => ({ side: s.side === 'right' ? 'left' : 'right' })),
    }),
    // Size and side survive a reload; the window itself starts closed.
    { name: 'carl-ui', partialize: (s) => ({ size: s.size, side: s.side }) },
  ),
)
