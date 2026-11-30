import { create } from 'zustand'
import type { ReportStatus, ReportType } from '../types'

// Client-only state: the list's filters and page survive navigating to a report and back.
interface ListFilterState {
  type?: ReportType
  status?: ReportStatus
  page: number
  setType: (type?: ReportType) => void
  setStatus: (status?: ReportStatus) => void
  setPage: (page: number) => void
}

export const useListFilters = create<ListFilterState>((set) => ({
  page: 1,
  setType: (type) => set({ type, page: 1 }),
  setStatus: (status) => set({ status, page: 1 }),
  setPage: (page) => set({ page }),
}))
