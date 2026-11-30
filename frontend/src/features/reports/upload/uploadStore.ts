import { create } from 'zustand'

// Client-only state. Server data lives in TanStack Query.

export interface UploadItem {
  key: string
  name: string
  progress: number
  state: 'uploading' | 'done' | 'error'
  reportId?: string
  error?: string
  leaving?: boolean
}

interface UploadState {
  uploads: UploadItem[]
  start: (key: string, name: string) => void
  progress: (key: string, progress: number) => void
  finish: (key: string, reportId: string) => void
  fail: (key: string, error: string) => void
  dismiss: (key: string) => void
  /** Plays the exit (same edge it entered from), then removes the message. */
  leave: (key: string) => void
}

const patch = (uploads: UploadItem[], key: string, change: Partial<UploadItem>) =>
  uploads.map((u) => (u.key === key ? { ...u, ...change } : u))

export const useUploads = create<UploadState>((set) => ({
  uploads: [],
  start: (key, name) => set((s) => ({ uploads: [{ key, name, progress: 0, state: 'uploading' }, ...s.uploads] })),
  progress: (key, progress) => set((s) => ({ uploads: patch(s.uploads, key, { progress }) })),
  finish: (key, reportId) =>
    set((s) => ({ uploads: patch(s.uploads, key, { state: 'done', progress: 100, reportId }) })),
  fail: (key, error) => set((s) => ({ uploads: patch(s.uploads, key, { state: 'error', error }) })),
  dismiss: (key) => set((s) => ({ uploads: s.uploads.filter((u) => u.key !== key) })),
  leave: (key) => {
    set((s) => ({ uploads: patch(s.uploads, key, { leaving: true }) }))
    setTimeout(() => set((s) => ({ uploads: s.uploads.filter((u) => u.key !== key) })), EXIT_MS)
  },
}))

const EXIT_MS = 180 // matches .tray-item[data-leaving] in index.css
