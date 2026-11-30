import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { Tabs } from './Tabs'

function Harness() {
  const [active, setActive] = useState('a')
  return (
    <Tabs
      label="Sections"
      active={active}
      onChange={setActive}
      tabs={[
        { key: 'a', label: 'Overview', content: <p>Overview panel</p> },
        { key: 'b', label: 'Records', content: <p>Records panel</p> },
        { key: 'c', label: 'Details', content: <p>Details panel</p> },
      ]}
    />
  )
}

test('tabs follow the WAI-ARIA keyboard pattern', async () => {
  render(<Harness />)
  const overview = screen.getByRole('tab', { name: 'Overview' })
  expect(overview).toHaveAttribute('aria-selected', 'true')
  expect(screen.getByRole('tabpanel')).toHaveTextContent('Overview panel')

  await userEvent.click(screen.getByRole('tab', { name: 'Records' }))
  expect(screen.getByRole('tabpanel')).toHaveTextContent('Records panel')

  await userEvent.keyboard('{ArrowRight}')
  expect(screen.getByRole('tab', { name: 'Details' })).toHaveFocus()
  expect(screen.getByRole('tabpanel')).toHaveTextContent('Details panel')

  await userEvent.keyboard('{ArrowRight}') // wraps to the first tab
  expect(overview).toHaveFocus()
  await userEvent.keyboard('{End}')
  expect(screen.getByRole('tab', { name: 'Details' })).toHaveAttribute('aria-selected', 'true')
  expect(screen.getAllByRole('tab').filter((t) => t.tabIndex === 0)).toHaveLength(1)
})
