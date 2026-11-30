/* Spot illustrations for empty, upload and problem states. Decorative only (aria-hidden):
   the text next to each one carries the meaning. Colours come from CSS custom properties.
   Every illustration sits on the notched rule from the Citco wordmark. */

const RULE = 'M8 92h44m6 0h18m6 0h18m6 0h18m6 0h22'

function Frame({ children }: { children: React.ReactNode }) {
  return (
    <svg
      className="illustration"
      viewBox="0 0 160 100"
      width="160"
      height="100"
      fill="none"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {children}
      <path d={RULE} stroke="var(--brand)" strokeWidth="2" />
    </svg>
  )
}

function Sheet({ x, y, tint = true }: { x: number; y: number; tint?: boolean }) {
  return (
    <g transform={`translate(${x} ${y})`}>
      <path
        d="M34 0H6a6 6 0 0 0-6 6v54a6 6 0 0 0 6 6h40a6 6 0 0 0 6-6V18z"
        fill={tint ? 'var(--brand-50)' : 'var(--surface)'}
        stroke="var(--brand)"
        strokeWidth="2"
      />
      <path d="M34 0v18h18" stroke="var(--brand)" strokeWidth="2" />
      <path d="M10 28h32M10 38h32M10 48h32M22 22v32" stroke="var(--brand-100)" strokeWidth="2" />
    </g>
  )
}

/** No reports yet: two empty sheets. */
export function EmptyReportsArt() {
  return (
    <Frame>
      <Sheet x={50} y={14} tint={false} />
      <Sheet x={62} y={20} />
      <circle cx="118" cy="26" r="11" fill="var(--brand)" />
      <path d="M118 21v10M113 26h10" stroke="var(--on-brand)" strokeWidth="2.25" />
    </Frame>
  )
}

/** Upload: a sheet going up into the system. The groups carry classes so the drop zone
 * can lift the sheet and the arrow badge on hover and while files are dragged over it. */
export function UploadArt() {
  return (
    <Frame>
      <ellipse className="ill-shadow" cx="80" cy="89" rx="26" ry="2.5" fill="var(--brand)" />
      <g className="ill-sheet">
        <Sheet x={54} y={22} />
      </g>
      <g className="ill-badge">
        <circle cx="80" cy="18" r="13" fill="var(--brand)" />
        <path d="M80 24V12M74.5 17.5 80 12l5.5 5.5" stroke="var(--on-brand)" strokeWidth="2.25" />
      </g>
    </Frame>
  )
}

/** No match: a magnifier over a sheet. */
export function NoResultsArt() {
  return (
    <Frame>
      <Sheet x={46} y={18} />
      <circle cx="102" cy="52" r="15" fill="var(--surface)" stroke="var(--brand)" strokeWidth="2.5" />
      <path d="m113 63 12 12" stroke="var(--brand)" strokeWidth="4" />
      <path d="M96 52h12" stroke="var(--brand)" strokeWidth="2.25" />
    </Frame>
  )
}

/** Problem: a sheet with a warning mark. */
export function ProblemArt() {
  return (
    <Frame>
      <Sheet x={50} y={18} />
      <path
        d="M106.2 30.6a4 4 0 0 1 6.9 0l15.6 27a4 4 0 0 1-3.5 6H94.1a4 4 0 0 1-3.5-6z"
        fill="var(--warning-bg)"
        stroke="var(--warning)"
        strokeWidth="2.25"
      />
      <path d="M109.6 41v10M109.6 56.5h.01" stroke="var(--warning)" strokeWidth="2.5" />
    </Frame>
  )
}

/** Rejected: the uploaded sheet with a warning badge (same layout as UploadArt). */
export function RejectedArt() {
  return (
    <Frame>
      <ellipse className="ill-shadow" cx="80" cy="89" rx="26" ry="2.5" fill="var(--brand)" />
      <g className="ill-sheet">
        <Sheet x={54} y={22} />
      </g>
      <g className="ill-badge">
        <path
          d="M76.5 6.5a4 4 0 0 1 7 0l11.2 19.5a4 4 0 0 1-3.5 6H68.8a4 4 0 0 1-3.5-6z"
          fill="var(--warning-dot)"
          stroke="var(--bg)"
          strokeWidth="3"
          paintOrder="stroke"
        />
        <path d="M80 13.5v8M80 26.5h.01" stroke="var(--on-brand)" strokeWidth="2.5" />
      </g>
    </Frame>
  )
}

/** Failed: the uploaded sheet with a cross badge (same layout as UploadArt). */
export function FailedArt() {
  return (
    <Frame>
      <ellipse className="ill-shadow" cx="80" cy="89" rx="26" ry="2.5" fill="var(--brand)" />
      <g className="ill-sheet">
        <Sheet x={54} y={22} />
      </g>
      <g className="ill-badge">
        <circle cx="80" cy="18" r="13" fill="var(--negative)" stroke="var(--bg)" strokeWidth="3" paintOrder="stroke" />
        <path d="m75 13 10 10M85 13 75 23" stroke="var(--on-brand)" strokeWidth="2.25" />
      </g>
    </Frame>
  )
}
