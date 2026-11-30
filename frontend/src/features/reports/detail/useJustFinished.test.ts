import { renderHook } from '@testing-library/react'
import type { ReportStatus } from '../types'
import { useJustFinished } from './useJustFinished'

type Props = { id: string; status: ReportStatus | undefined }

test('true only when the open report finishes, never when switching reports', () => {
  const { result, rerender } = renderHook(({ id, status }: Props) => useJustFinished(id, status), {
    initialProps: { id: 'a', status: 'EXTRACTED' } as Props,
  })
  expect(result.current).toBe(false)

  rerender({ id: 'a', status: 'DONE' }) // finished while watched
  expect(result.current).toBe(true)

  rerender({ id: 'b', status: 'DONE' }) // switched to a report that was already done
  expect(result.current).toBe(false)

  rerender({ id: 'c', status: undefined }) // loading another report
  rerender({ id: 'c', status: 'DONE' })
  expect(result.current).toBe(false)
})
