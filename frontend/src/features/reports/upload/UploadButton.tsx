import { Upload } from '../../../shared/icons/index'
import { useRef } from 'react'
import { ACCEPTED, useUploader } from './useUploader'

export function UploadButton({
  variant = 'primary',
  label = 'Upload report',
}: {
  variant?: 'primary' | 'on-dark'
  label?: string
}) {
  const input = useRef<HTMLInputElement>(null)
  const upload = useUploader()
  return (
    <>
      <button
        type="button"
        className={`btn ${variant === 'on-dark' ? 'btn-on-dark' : 'btn-primary'}`}
        onClick={() => input.current?.click()}
      >
        <Upload aria-hidden="true" />
        {label}
      </button>
      <input
        ref={input}
        type="file"
        accept={ACCEPTED.join(',')}
        multiple
        hidden
        data-testid="file-input"
        onChange={(e) => {
          void upload(e.target.files)
          e.target.value = ''
        }}
      />
    </>
  )
}
