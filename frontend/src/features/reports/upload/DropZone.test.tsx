import { fireEvent, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { vi } from 'vitest'
import { renderWithProviders } from '../../../shared/test/render'
import { DropZone } from './DropZone'

test('the whole area is one button that opens the file picker', async () => {
  renderWithProviders(<DropZone />)
  const zone = screen.getByRole('button', { name: /Select files/ })
  const click = vi.spyOn(screen.getByTestId('dropzone-input') as HTMLInputElement, 'click')
  await userEvent.click(screen.getByText('Click anywhere in this area, or drag files to it.'))
  expect(click).toHaveBeenCalledTimes(1)
  zone.focus()
  await userEvent.keyboard('{Enter}')
  expect(click).toHaveBeenCalledTimes(2)
})

test('dragging files over the area changes its state and words', () => {
  renderWithProviders(<DropZone />)
  const zone = screen.getByRole('button', { name: /Select files/ })
  fireEvent.dragOver(zone)
  expect(zone).toHaveClass('dropzone-over')
  expect(zone).toHaveAccessibleName(/Drop the files to upload them/)
  fireEvent.dragLeave(zone)
  expect(zone).not.toHaveClass('dropzone-over')
})
