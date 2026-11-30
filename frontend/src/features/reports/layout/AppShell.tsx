import { Upload } from '../../../shared/icons/index'
import { useEffect, useState } from 'react'
import { Link, Outlet } from 'react-router'
import { Logo } from '../../../shared/components/Logo'
import { ReportList } from '../list/ReportList'
import { ReportTabs } from '../tabs/ReportTabs'
import { UploadButton } from '../upload/UploadButton'
import { UploadTray } from '../upload/UploadTray'
import { useUploader } from '../upload/useUploader'

/** Header + report sidebar + content: every report, tab and upload is one click away. */
export function AppShell() {
  const upload = useUploader()
  const dragging = useWindowFileDrag((files) => void upload(files))

  return (
    <div className="app">
      <a className="skip-link" href="#main">
        Go to the main content
      </a>
      <header className="topbar">
        <Link to="/" className="brand" aria-label="Citco Business Insights: go to the start page">
          <Logo className="brand-logo" />
          <span className="brand-divider" aria-hidden="true" />
          <span className="brand-product">Business Insights</span>
        </Link>
        <UploadButton variant="on-dark" />
      </header>
      <div className="workspace">
        <ReportList />
        <main id="main" className="content" tabIndex={-1}>
          <ReportTabs />
          <Outlet />
        </main>
      </div>
      <UploadTray />
      {dragging && (
        <div className="drop-overlay" aria-hidden="true">
          <div className="drop-overlay-card">
            <Upload />
            <p>Drop the files here to upload them.</p>
            <p className="muted">Use CSV or Excel (.xlsx) files of 10 MB or less.</p>
          </div>
        </div>
      )}
    </div>
  )
}

/** Shows a page-wide drop target while files are dragged over the window. */
function useWindowFileDrag(onDrop: (files: FileList) => void) {
  const [dragging, setDragging] = useState(false)
  useEffect(() => {
    let depth = 0
    const hasFiles = (e: DragEvent) => !!e.dataTransfer?.types.includes('Files')
    const enter = (e: DragEvent) => {
      if (!hasFiles(e)) return
      depth += 1
      setDragging(true)
    }
    const leave = (e: DragEvent) => {
      if (!hasFiles(e)) return
      depth = Math.max(0, depth - 1)
      if (depth === 0) setDragging(false)
    }
    const over = (e: DragEvent) => {
      if (hasFiles(e)) e.preventDefault()
    }
    const drop = (e: DragEvent) => {
      if (!hasFiles(e)) return
      e.preventDefault()
      depth = 0
      setDragging(false)
      if (e.dataTransfer?.files.length) onDrop(e.dataTransfer.files)
    }
    window.addEventListener('dragenter', enter)
    window.addEventListener('dragleave', leave)
    window.addEventListener('dragover', over)
    window.addEventListener('drop', drop)
    return () => {
      window.removeEventListener('dragenter', enter)
      window.removeEventListener('dragleave', leave)
      window.removeEventListener('dragover', over)
      window.removeEventListener('drop', drop)
    }
  }, [onDrop])
  return dragging
}
