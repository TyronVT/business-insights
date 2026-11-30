import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { vi } from 'vitest'
import { DatePicker } from './DatePicker'

function Harness({ onChange, min }: { onChange: (v: string) => void; min?: string }) {
  const [value, setValue] = useState('')
  return (
    <DatePicker
      label="From date"
      value={value}
      min={min}
      defaultMonth="2026-03-01"
      onChange={(v) => {
        setValue(v)
        onChange(v)
      }}
    />
  )
}

test('opens a calendar on the data month and picks a day', async () => {
  const onChange = vi.fn()
  render(<Harness onChange={onChange} />)
  const trigger = screen.getByRole('button', { name: 'From date Any date' })
  await userEvent.click(trigger)

  const dialog = await screen.findByRole('dialog', { name: 'From date: choose a date' })
  expect(within(dialog).getByText('March 2026')).toBeInTheDocument()
  await userEvent.click(within(dialog).getByRole('button', { name: /March 9th, 2026/ }))
  expect(onChange).toHaveBeenCalledWith('2026-03-09')
  expect(screen.getByRole('button', { name: 'From date 9 Mar 2026' })).toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'From date 9 Mar 2026' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Clear' }))
  expect(onChange).toHaveBeenLastCalledWith('')
})

test('days outside the allowed range cannot be picked', async () => {
  render(<Harness onChange={() => {}} min="2026-03-10" />)
  await userEvent.click(screen.getByRole('button', { name: 'From date Any date' }))
  const dialog = await screen.findByRole('dialog')
  expect(within(dialog).getByRole('button', { name: /March 9th, 2026/ })).toBeDisabled()
  expect(within(dialog).getByRole('button', { name: /March 10th, 2026/ })).toBeEnabled()
})

test('keyboard: arrow keys move between days, Enter picks', async () => {
  const onChange = vi.fn()
  render(<Harness onChange={onChange} min="2026-03-10" />)
  await userEvent.click(screen.getByRole('button', { name: 'From date Any date' }))
  await screen.findByRole('dialog')
  // Focus starts on the first selectable day (10 Mar); one row down is a week later.
  await userEvent.keyboard('{ArrowDown}{Enter}')
  expect(onChange).toHaveBeenCalledWith('2026-03-17')
})
