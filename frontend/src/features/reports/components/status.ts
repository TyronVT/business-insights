import type { Health } from '../types'

const STATUS_LABELS: Record<string, string> = {
  not_started: 'Not started',
  in_progress: 'In progress',
  blocked: 'Blocked',
  done: 'Done',
}

const HEALTH_LABELS: Record<Health, string> = {
  off_track: 'Off track',
  at_risk: 'At risk',
  on_track: 'On track',
  completed: 'Completed',
}

export const statusLabel = (status: string) => STATUS_LABELS[status] ?? status
export const healthLabel = (h: Health) => HEALTH_LABELS[h]
