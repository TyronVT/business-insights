import { create } from 'zustand'
import { persist } from 'zustand/middleware'

// Client-only state: which reports are open as tabs. Kept in localStorage so tabs survive a
// reload; if storage is blocked, tabs simply start empty.

interface OpenTabsState {
  ids: string[]
  open: (id: string) => void
  close: (id: string) => void
}

export const useOpenTabs = create<OpenTabsState>()(
  persist(
    (set) => ({
      ids: [],
      open: (id) => set((s) => (s.ids.includes(id) ? s : { ids: [...s.ids, id] })),
      close: (id) => set((s) => ({ ids: s.ids.filter((t) => t !== id) })),
    }),
    { name: 'business-insights-open-tabs' },
  ),
)
