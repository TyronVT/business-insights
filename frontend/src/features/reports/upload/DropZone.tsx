import { useRef, useState } from 'react'
import { UploadArt } from '../../../shared/icons/illustrations'
import { ACCEPTED, useUploader } from './useUploader'

/** The whole area is one button: click anywhere (or press Enter/Space) to choose files,
 * or drop files on it. Drag and drop is never required. */
export function DropZone() {
  const input = useRef<HTMLInputElement>(null)
  const upload = useUploader()
  const [over, setOver] = useState(false)
  return (
    <>
      <button
        type="button"
        className={`dropzone${over ? ' dropzone-over' : ''}`}
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault()
          e.stopPropagation()
          setOver(false)
          void upload(e.dataTransfer.files)
        }}
      >
        <UploadArt />
        <span className="dropzone-title">{over ? 'Drop the files to upload them' : 'Select files'}</span>
        <span className="dropzone-help">Click anywhere in this area, or drag files to it.</span>
      </button>
      <input
        ref={input}
        type="file"
        accept={ACCEPTED.join(',')}
        multiple
        hidden
        data-testid="dropzone-input"
        onChange={(e) => {
          void upload(e.target.files)
          e.target.value = ''
        }}
      />
    </>
  )
}
