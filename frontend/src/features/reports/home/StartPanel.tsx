import { useEffect } from 'react'
import { TYPE_ICONS, TYPE_LABELS } from '../reportTypes'
import type { ReportType } from '../types'
import { DropZone } from '../upload/DropZone'

/** First screen: one task only, upload a file. */
export function StartPanel() {
  useEffect(() => {
    document.title = 'Business Insights · Citco'
  }, [])

  return (
    <div className="page start">
      <section className="start-card" aria-labelledby="start-heading">
        <h1 id="start-heading">Upload a file to get started</h1>
        <p className="muted">
          Upload a CSV or Excel (.xlsx) file of 10 MB or less. The system identifies the report type and makes a
          dashboard.
        </p>
        <DropZone />
        <div className="start-types">
          <p className="muted">The system can identify these report types:</p>
          <ul>
            {(Object.keys(TYPE_LABELS) as ReportType[]).map((t) => {
              const Icon = TYPE_ICONS[t]
              return (
                <li key={t} className="chip">
                  <Icon aria-hidden="true" />
                  {TYPE_LABELS[t]}
                </li>
              )
            })}
          </ul>
        </div>
      </section>
    </div>
  )
}
