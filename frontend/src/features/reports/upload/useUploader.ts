import { useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { ApiError, uploadFile } from '../../../shared/api/client'
import { useOpenTabs } from '../tabs/openTabsStore'
import type { ReportSummary } from '../types'
import { useUploads } from './uploadStore'

export const MAX_BYTES = 10 * 1024 * 1024
export const ACCEPTED = ['.csv', '.xlsx']

export function validateFile(file: File): string | null {
  const name = file.name.toLowerCase()
  if (!ACCEPTED.some((ext) => name.endsWith(ext))) return 'Use a .csv or .xlsx file.'
  if (file.size > MAX_BYTES) return 'The file is too large. The maximum size is 10 MB.'
  return null
}

/** Uploads files with progress. Each uploaded report opens in a tab; the first one shows. */
export function useUploader() {
  const { start, progress, finish, fail, leave } = useUploads()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const openTab = useOpenTabs((s) => s.open)

  async function send(file: File): Promise<string | null> {
    const key = crypto.randomUUID()
    start(key, file.name)
    const problem = validateFile(file)
    if (problem) {
      fail(key, problem)
      return null
    }
    try {
      const report = await uploadFile<ReportSummary>(file, (p) => progress(key, p))
      finish(key, report.id)
      setTimeout(() => leave(key), 8000)
      return report.id
    } catch (e) {
      fail(key, e instanceof ApiError ? e.message : 'The upload failed. Upload the file again.')
      return null
    }
  }

  return async function upload(files: FileList | File[] | null) {
    const list = Array.from(files ?? [])
    if (list.length === 0) return
    const ids = await Promise.all(list.map(send))
    await queryClient.invalidateQueries({ queryKey: ['reports'] })
    const uploaded = ids.filter((id): id is string => id !== null)
    uploaded.forEach(openTab)
    if (uploaded.length > 0) void navigate(`/reports/${uploaded[0]}`)
  }
}
