/* Citco Business Insights icon set.
   Drawn for this product on a 24px grid: 1.75px stroke, round caps and joins, 2px corner radius.
   Report-type marks are two-tone (a 14% tint of the current colour) so they read at a glance.
   Icons are decorative: pair each one with visible text, and keep aria-hidden on the icon. */

import type { ReactNode, SVGProps } from 'react'

export type IconProps = SVGProps<SVGSVGElement>
export type IconComponent = (props: IconProps) => ReactNode

const TINT = 0.14

function icon(name: string, body: ReactNode): IconComponent {
  const Component = (props: IconProps) => (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      width="24"
      height="24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      {...props}
    >
      {body}
    </svg>
  )
  Component.displayName = name
  return Component
}

const doc = 'M14 3.5H7a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8.5z'
const ring = <circle cx="12" cy="12" r="8.75" />

/* ---------- Actions ---------- */

export const Upload = icon(
  'Upload',
  <>
    <path d="M12 15V4.5" />
    <path d="M7.75 8.5 12 4.25l4.25 4.25" />
    <path d="M4 14.5v3.5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3.5" />
  </>,
)

export const Search = icon(
  'Search',
  <>
    <circle cx="10.75" cy="10.75" r="6.25" />
    <path d="m15.5 15.5 4.5 4.5" />
  </>,
)

export const X = icon('X', <path d="M6.5 6.5l11 11M17.5 6.5l-11 11" />)
export const Check = icon('Check', <path d="M5.5 12.5 9.75 16.75 18.5 8" />)
export const ChevronLeft = icon('ChevronLeft', <path d="M14.5 6 8.5 12l6 6" />)
export const ChevronRight = icon('ChevronRight', <path d="m9.5 6 6 6-6 6" />)
export const ChevronDown = icon('ChevronDown', <path d="m6 9.5 6 6 6-6" />)

export const Plus = icon('Plus', <path d="M12 5.5v13M5.5 12h13" />)

/** Funnel: filter. */
export const Filter = icon('Filter', <path d="M4.5 5.5h15l-5.75 7v5.25l-3.5 1.75v-7z" />)

export const Download = icon(
  'Download',
  <>
    <path d="M12 4.5V15" />
    <path d="M7.75 11 12 15.25 16.25 11" />
    <path d="M4 15.5v2.5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2.5" />
  </>,
)

/** Three columns: choose which columns show. */
export const Columns = icon(
  'Columns',
  <>
    <rect x="3.5" y="4.5" width="17" height="15" rx="2" />
    <path d="M9.25 4.5v15M14.75 4.5v15" />
  </>,
)

export const Calendar = icon(
  'Calendar',
  <>
    <rect x="3.5" y="5" width="17" height="15" rx="2" />
    <path d="M3.5 9.5h17M8 3v4M16 3v4" />
  </>,
)

export const ArrowUp = icon(
  'ArrowUp',
  <>
    <path d="M12 19V5.5" />
    <path d="M6.75 10.5 12 5.25l5.25 5.25" />
  </>,
)

export const ArrowDown = icon(
  'ArrowDown',
  <>
    <path d="M12 5v13.5" />
    <path d="M6.75 13.5 12 18.75l5.25-5.25" />
  </>,
)

export const ArrowUpDown = icon(
  'ArrowUpDown',
  <>
    <path d="M8 19V5" />
    <path d="M4.75 8.25 8 5l3.25 3.25" />
    <path d="M16 5v14" />
    <path d="M12.75 15.75 16 19l3.25-3.25" />
  </>,
)

/* ---------- Status ---------- */

export const CheckCircle2 = icon(
  'CheckCircle',
  <>
    {ring}
    <path d="m8.25 12.25 2.5 2.5 5-5" />
  </>,
)

export const XCircle = icon(
  'XCircle',
  <>
    {ring}
    <path d="m9.25 9.25 5.5 5.5m0-5.5-5.5 5.5" />
  </>,
)

export const AlertTriangle = icon(
  'AlertTriangle',
  <>
    <path d="M10.3 4.4a2 2 0 0 1 3.4 0l7.1 12.3a2 2 0 0 1-1.7 3H4.9a2 2 0 0 1-1.7-3z" />
    <path d="M12 9.5v4" />
    <path d="M12 16.75h.01" />
  </>,
)

export const Clock = icon(
  'Clock',
  <>
    {ring}
    <path d="M12 7.5V12l3 2" />
  </>,
)

/** Three-quarter arc; rotate it with the .icon-spin class. */
export const Loader2 = icon(
  'Spinner',
  <>
    <circle cx="12" cy="12" r="8.75" strokeOpacity={0.25} />
    <path d="M12 3.25A8.75 8.75 0 0 1 20.75 12" />
  </>,
)

export const Info = icon(
  'Info',
  <>
    {ring}
    <path d="M12 11v5" />
    <path d="M12 7.75h.01" />
  </>,
)

/* ---------- Data ---------- */

export const TrendingUp = icon(
  'TrendUp',
  <>
    <path d="m3.5 17 5.75-5.75 4 4L20.25 8" />
    <path d="M14.75 8h5.5v5.5" />
  </>,
)

export const TrendingDown = icon(
  'TrendDown',
  <>
    <path d="m3.5 7 5.75 5.75 4-4L20.25 16" />
    <path d="M14.75 16h5.5v-5.5" />
  </>,
)

export const BarChart3 = icon(
  'ChartView',
  <>
    <path d="M4 20h16" />
    <path d="M7 16.5V11" />
    <path d="M12 16.5V6.5" />
    <path d="M17 16.5v-3.5" />
  </>,
)

export const Table2 = icon(
  'TableView',
  <>
    <rect x="3.5" y="4.5" width="17" height="15" rx="2" />
    <path d="M3.5 9.5h17M3.5 14.5h17M9.5 9.5v10" />
  </>,
)

/* ---------- Files ---------- */

export const FileSpreadsheet = icon(
  'FileSheet',
  <>
    <path d={doc} fill="currentColor" fillOpacity={TINT} />
    <path d="M14 3.5v5h5" />
    <path d="M8.5 12.5h7M8.5 16h7M12 11v6.5" />
  </>,
)

export const FileQuestion = icon(
  'FileUnknown',
  <>
    <path d={doc} />
    <path d="M14 3.5v5h5" />
    <path d="M10 12.25a2 2 0 1 1 2.75 1.85c-.45.2-.75.6-.75 1.1v.3" />
    <path d="M12 17.75h.01" />
  </>,
)

/* Document with a status badge in the lower right. The badge is cut out of the page by a
   gap in --icon-knockout (set it to the background behind the icon; white by default). */
const KNOCKOUT = 'var(--icon-knockout, #fff)'
const docOpen = 'M11 20.5H7a2 2 0 0 1-2-2v-13a2 2 0 0 1 2-2h7l5 5v2.75'
const triangle = 'M16.2 13.5a1.5 1.5 0 0 1 2.6 0l3.3 5.75a1.5 1.5 0 0 1-1.3 2.25h-6.6a1.5 1.5 0 0 1-1.3-2.25z'

/** The file was read but not accepted (rejected): page plus a warning triangle. */
export const FileWarning = icon(
  'FileWarning',
  <>
    <path d={docOpen} fill="currentColor" fillOpacity={TINT} />
    <path d="M14 3.5v5h5" />
    <path d="M8.5 12h5M8.5 15.5h2.5" />
    <path d={triangle} fill={KNOCKOUT} stroke={KNOCKOUT} strokeWidth={4} />
    <path d={triangle} fill="currentColor" />
    <path d="M17.5 15.9v2.1M17.5 19.95v.01" stroke={KNOCKOUT} strokeWidth={1.6} />
  </>,
)

/** The file could not be read (failed): page plus a cross in a disc. */
export const FileError = icon(
  'FileError',
  <>
    <path d={docOpen} fill="currentColor" fillOpacity={TINT} />
    <path d="M14 3.5v5h5" />
    <path d="M8.5 12h5M8.5 15.5h2.5" />
    <circle cx="17.5" cy="17.5" r="4.25" fill={KNOCKOUT} stroke={KNOCKOUT} strokeWidth={4} />
    <circle cx="17.5" cy="17.5" r="4.25" fill="currentColor" />
    <path d="m16 16 3 3M19 16l-3 3" stroke={KNOCKOUT} strokeWidth={1.6} />
  </>,
)

export const Files = icon(
  'Files',
  <>
    <path d="M8.5 6.5V5a1.5 1.5 0 0 1 1.5-1.5h5.5l4 4V16a1.5 1.5 0 0 1-1.5 1.5h-1" />
    <path
      d="M5 8.5a1.5 1.5 0 0 1 1.5-1.5h5.5l3.5 3.5v8.5A1.5 1.5 0 0 1 14 20.5H6.5A1.5 1.5 0 0 1 5 19z"
      fill="currentColor"
      fillOpacity={TINT}
    />
  </>,
)

export const Inbox = icon(
  'Empty',
  <>
    <path d="M3.5 13.5 6 6h12l2.5 7.5" />
    <path d="M3.5 13.5V18a1.5 1.5 0 0 0 1.5 1.5h14a1.5 1.5 0 0 0 1.5-1.5v-4.5h-5L14 16h-4l-1.5-2.5z" />
  </>,
)

/* ---------- Report types (two-tone) ---------- */

/** Financial: a banknote with value marks. */
export const FinancialMark = icon(
  'Financial',
  <>
    <rect x="2.75" y="6.25" width="18.5" height="11.5" rx="2" fill="currentColor" fillOpacity={TINT} />
    <circle cx="12" cy="12" r="2.6" />
    <path d="M6.25 9.5h.01M17.75 14.5h.01" />
  </>,
)

/** Attendance: a calendar day with a check mark. */
export const AttendanceMark = icon(
  'Attendance',
  <>
    <rect x="3.5" y="5" width="17" height="15" rx="2" fill="currentColor" fillOpacity={TINT} />
    <path d="M3.5 9.5h17M8 3v4M16 3v4" />
    <path d="m9 14.75 2 2 4-4" />
  </>,
)

/** Project status: timeline bars with a milestone. */
export const ProjectMark = icon(
  'ProjectStatus',
  <>
    <rect x="3.5" y="4.75" width="8.5" height="3.75" rx="1.25" fill="currentColor" fillOpacity={TINT} />
    <rect x="7.5" y="10.25" width="10" height="3.75" rx="1.25" fill="currentColor" fillOpacity={TINT} />
    <rect x="4.5" y="15.75" width="7" height="3.75" rx="1.25" fill="currentColor" fillOpacity={TINT} />
    <path d="m17.75 15.5 2 2-2 2-2-2z" />
  </>,
)
