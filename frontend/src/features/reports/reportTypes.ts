import { AttendanceMark, FinancialMark, ProjectMark, type IconComponent } from '../../shared/icons/index'
import type { ReportType } from './types'

// Everything the frontend knows per report type. Dashboards are rendered from server data,
// so a new report type only needs an entry here (and optional colours for its categories).

export const TYPE_LABELS: Record<ReportType, string> = {
  financial: 'Financial',
  attendance: 'Attendance',
  project_status: 'Project status',
}

export const TYPE_ICONS: Record<ReportType, IconComponent> = {
  financial: FinancialMark,
  attendance: AttendanceMark,
  project_status: ProjectMark,
}

export const TYPE_DESCRIPTIONS: Record<ReportType, string> = {
  financial: 'Money in and money out. Typical columns: date, category, amount, revenue or expense.',
  attendance: 'Who was present and when. Typical columns: employee, date, status, hours worked.',
  project_status:
    'Progress of project work. Typical columns: project, task, owner, status, percent complete, due date.',
}

// Colours that carry meaning (all at least 4.7:1 against white): by series key and by
// category label. Charts always pair colour with a text label or legend.
export const SERIES_COLORS: Record<string, string> = { revenue: '#15803D', expense: '#B91C1C' }
export const CATEGORY_COLORS: Record<string, string> = {
  Present: '#15803D',
  Late: '#B45309',
  Absent: '#B91C1C',
  'On leave': '#64748B',
  Done: '#15803D',
  'In progress': '#2563EB',
  Blocked: '#B91C1C',
  'Not started': '#64748B',
}
export const PALETTE = ['#012B73', '#0E7C86', '#6D28D9', '#B45309', '#2563EB', '#64748B']
