import { create } from 'zustand'
import { persist } from 'zustand/middleware'

/** small = floating card on the right, half = right half of the screen, full = whole screen */
export type CarlSize = 'small' | 'half' | 'full'

interface CarlUiState {
  open: boolean
  size: CarlSize
  /** CopilotChat stays mounted once opened, so closing the window does not abort a streaming answer. */
  everOpened: boolean
  openCarl: () => void
  closeCarl: () => void
  toggleCarl: () => void
  setSize: (s: CarlSize) => void
}

export const useCarlUi = create<CarlUiState>()(
  persist(
    (set) => ({
      open: false,
      size: 'small',
      everOpened: false,
      openCarl: () => set({ open: true, everOpened: true }),
      closeCarl: () => set({ open: false }),
      toggleCarl: () => set((s) => ({ open: !s.open, everOpened: true })),
      setSize: (size) => set({ size }),
    }),
    // Only the chosen size survives a reload; the window itself starts closed.
    { name: 'carl-ui', partialize: (s) => ({ size: s.size }) },
  ),
)
