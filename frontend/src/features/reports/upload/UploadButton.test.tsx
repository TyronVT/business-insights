import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, vi } from 'vitest'
import { renderWithProviders } from '../../../shared/test/render'
import { UploadButton } from './UploadButton'
import { UploadTray } from './UploadTray'
import { useUploads } from './uploadStore'

afterEach(() => {
  vi.unstubAllGlobals()
  useUploads.setState({ uploads: [] })
})

test('refuses unsupported and oversized files before sending anything', async () => {
  const send = vi.spyOn(XMLHttpRequest.prototype, 'send')
  renderWithProviders(
    <>
      <UploadButton />
      <UploadTray />
    </>,
  )
  expect(screen.getByRole('button', { name: 'Upload report' })).toBeInTheDocument()

  const input = screen.getByTestId('file-input')
  const big = new File(['x'], 'big.csv', { type: 'text/csv' })
  Object.defineProperty(big, 'size', { value: 11 * 1024 * 1024 })
  await userEvent.upload(input, [new File(['hello'], 'notes.txt'), big], { applyAccept: false })

  expect(await screen.findByText('Use a .csv or .xlsx file.')).toBeInTheDocument()
  expect(screen.getByText('The file is too large. The maximum size is 10 MB.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Close the message for notes.txt' })).toBeInTheDocument()
  expect(send).not.toHaveBeenCalled()
})
