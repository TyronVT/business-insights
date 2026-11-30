import { CheckCircle2, Loader2, X, XCircle } from '../../../shared/icons/index'
import { Link } from 'react-router'
import { useUploads } from './uploadStore'
import { Tip } from '../../../shared/components/Tip'

/** Upload progress and results, announced politely to screen readers. */
export function UploadTray() {
  const { uploads, leave } = useUploads()
  return (
    <section className="tray" aria-label="Uploads" aria-live="polite">
      {uploads.map((u) => (
        <div key={u.key} className={`tray-item tray-${u.state}`} data-leaving={u.leaving || undefined}>
          {u.state === 'uploading' && <Loader2 aria-hidden="true" className="icon-spin" />}
          {u.state === 'done' && <CheckCircle2 aria-hidden="true" />}
          {u.state === 'error' && <XCircle aria-hidden="true" />}
          <div className="tray-body">
            <Tip truncated text={u.name} className="tray-name" render={<p />}>
              {u.name}
            </Tip>
            {u.state === 'uploading' && (
              <progress max={100} value={u.progress} aria-label={`Upload progress for ${u.name}`}>
                {u.progress}%
              </progress>
            )}
            {u.state === 'done' && (
              <p>
                The file is uploaded. The system now processes it.{' '}
                {u.reportId && <Link to={`/reports/${u.reportId}`}>Open report</Link>}
              </p>
            )}
            {u.state === 'error' && <p role="alert">{u.error}</p>}
          </div>
          {u.state !== 'uploading' && (
            <button
              type="button"
              className="btn btn-icon btn-ghost"
              onClick={() => leave(u.key)}
              aria-label={`Close the message for ${u.name}`}
            >
              <X aria-hidden="true" />
            </button>
          )}
        </div>
      ))}
    </section>
  )
}
