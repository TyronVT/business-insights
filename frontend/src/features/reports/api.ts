import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ApiError, apiGet } from '../../shared/api/client'
import {
  isFinal,
  type Dashboard,
  type Page,
  type RecordsPage,
  type RejectedRow,
  type ReportFields,
  type ReportDetail,
  type ReportStatus,
  type ReportSummary,
  type ReportType,
} from './types'

const POLL_MS = 2000

export const hasPending = (items: { status: ReportStatus }[] | undefined) => !!items?.some((r) => !isFinal(r.status))

export interface ReportFilters {
  type?: ReportType
  status?: ReportStatus
  page: number
  pageSize: number
}

export function useReports(f: ReportFilters) {
  return useQuery({
    queryKey: ['reports', f],
    queryFn: () =>
      apiGet<Page<ReportSummary>>('/api/reports', {
        type: f.type,
        status: f.status,
        page: f.page,
        page_size: f.pageSize,
      }),
    placeholderData: keepPreviousData,
    // Keep refreshing while anything on screen is still being processed.
    refetchInterval: (query) => (hasPending(query.state.data?.items) ? POLL_MS : false),
  })
}

export function useReport(id: string) {
  return useQuery({
    queryKey: ['report', id],
    queryFn: () => apiGet<ReportDetail>(`/api/reports/${id}`),
    refetchInterval: (query) => (query.state.data && !isFinal(query.state.data.status) ? POLL_MS : false),
  })
}

/** `filters` is the JSON list from the URL; every figure is then built from matching records. */
export function useDashboard(id: string, enabled: boolean, filters?: string) {
  return useQuery({
    queryKey: ['dashboard', id, filters ?? null],
    queryFn: () => apiGet<Dashboard>(`/api/reports/${id}/dashboard`, { filters }),
    enabled,
    placeholderData: keepPreviousData,
    retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 1,
  })
}

export type RecordParams = Record<string, string | number | undefined>

export function useRecords(id: string, params: RecordParams, enabled = true) {
  return useQuery({
    queryKey: ['records', id, params],
    queryFn: () => apiGet<RecordsPage>(`/api/reports/${id}/records`, params),
    placeholderData: keepPreviousData,
    enabled,
  })
}

export function useFields(id: string) {
  return useQuery({
    queryKey: ['fields', id],
    queryFn: () => apiGet<ReportFields>(`/api/reports/${id}/fields`),
    staleTime: Infinity,
  })
}

/** Link to the CSV of the records the current filters, search and sort select. */
export function exportUrl(id: string, params: RecordParams): string {
  const query = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== '') query.set(k, String(v))
  const qs = query.toString()
  return `/api/reports/${id}/records.csv${qs ? `?${qs}` : ''}`
}

export function useRejectedRows(id: string, page: number, enabled: boolean) {
  return useQuery({
    queryKey: ['rejected', id, page],
    queryFn: () => apiGet<Page<RejectedRow>>(`/api/reports/${id}/rejected-rows`, { page, page_size: 10 }),
    enabled,
    placeholderData: keepPreviousData,
  })
}
