import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { vi } from 'vitest'
import { Select } from './Select'

const options = [
  { value: '', label: 'All' },
  { value: 'DONE', label: 'Ready' },
  { value: 'FAILED', label: 'Failed' },
]

function Harness({ onChange }: { onChange: (v: string) => void }) {
  const [value, setValue] = useState('')
  return (
    <Select
      label="Status"
      value={value}
      options={options}
      onChange={(v) => {
        setValue(v)
        onChange(v)
      }}
    />
  )
}

test('labelled select opens on click and reports the chosen value', async () => {
  const onChange = vi.fn()
  render(<Harness onChange={onChange} />)
  const trigger = screen.getByRole('combobox', { name: 'Status' })
  expect(trigger).toHaveTextContent('All')

  await userEvent.click(trigger)
  await userEvent.click(await screen.findByRole('option', { name: 'Failed' }))
  expect(onChange).toHaveBeenCalledWith('FAILED')
  expect(trigger).toHaveTextContent('Failed')
})

test('select works from the keyboard', async () => {
  const onChange = vi.fn()
  render(<Harness onChange={onChange} />)
  screen.getByRole('combobox', { name: 'Status' }).focus()
  await userEvent.keyboard('{Enter}')
  expect(await screen.findByRole('listbox')).toBeInTheDocument()
  await userEvent.keyboard('{ArrowDown}{Enter}')
  expect(onChange).toHaveBeenCalledWith('DONE')
})
