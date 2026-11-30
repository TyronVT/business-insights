export const DAY = 86_400_000
export const time = (iso: string) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`)

/** Ticks: month starts for long spans (quarters past a year, Januaries past three, so the
 * labels never touch), Mondays for short ones. */
export function ticks(from: number, to: number): { at: number; label: string }[] {
  const out: { at: number; label: string }[] = []
  const d = new Date(from)
  if (to - from > 60 * DAY) {
    const months = (to - from) / (30.44 * DAY)
    const step = months > 36 ? 12 : months > 12 ? 3 : 1
    d.setUTCDate(1)
    d.setUTCMonth(d.getUTCMonth() + 1)
    while (d.getUTCMonth() % step) d.setUTCMonth(d.getUTCMonth() + 1)
    for (; d.getTime() <= to; d.setUTCMonth(d.getUTCMonth() + step)) {
      const month = d.toLocaleDateString('en-GB', { month: 'short', timeZone: 'UTC' })
      const first = out.length === 0 || d.getUTCMonth() === 0
      out.push({ at: d.getTime(), label: first ? `${month} ${d.getUTCFullYear()}` : month })
    }
  } else {
    d.setUTCDate(d.getUTCDate() + ((8 - d.getUTCDay()) % 7 || 7))
    for (; d.getTime() <= to; d.setUTCDate(d.getUTCDate() + 7)) {
      out.push({
        at: d.getTime(),
        label: d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' }),
      })
    }
  }
  return out
}
