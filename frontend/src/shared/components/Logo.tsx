// Citco wordmark: spaced serif letters over a rule broken by small notches.
export function Logo({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 120 34" role="img" aria-label="Citco" focusable="false">
      <text
        x="60"
        y="20"
        textAnchor="middle"
        fontFamily="Georgia, 'Times New Roman', serif"
        fontSize="19"
        letterSpacing="6"
        fill="currentColor"
      >
        CITCO
      </text>
      <path d="M4 29h30m4 0h12m4 0h12m4 0h12m4 0h30" stroke="currentColor" strokeWidth="1.6" />
    </svg>
  )
}
