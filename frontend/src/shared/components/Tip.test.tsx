import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Tip, TooltipLayer } from './Tip'

// jsdom has no layout: make every element with "Employee" in it report cut-off text.
beforeAll(() => {
  Object.defineProperty(HTMLElement.prototype, 'scrollWidth', {
    configurable: true,
    get() {
      return (this as HTMLElement).textContent?.includes('Employee') ? 180 : 100
    },
  })
  Object.defineProperty(HTMLElement.prototype, 'clientWidth', { configurable: true, get: () => 100 })
})

test('truncated text shows its tooltip only when it is cut off', async () => {
  render(
    <TooltipLayer>
      <Tip truncated text="Employee 007 (Contractor – Luxembourg Office)">
        Employee 007 (Contractor – Lu…
      </Tip>
      <Tip truncated text="Jo">
        Jo
      </Tip>
    </TooltipLayer>,
  )
  const [long, short] = [screen.getByText(/Employee 007/), screen.getByText('Jo')]

  await userEvent.hover(short)
  await new Promise((r) => setTimeout(r, 700))
  expect(document.querySelector('.tooltip')).toBeNull()

  await userEvent.hover(long)
  expect(await screen.findByText('Employee 007 (Contractor – Luxembourg Office)', {}, { timeout: 1500 })).toBeVisible()
})
