import { NavLink, useMatch, useNavigate } from 'react-router'
import { useReport } from '../api'
import { TYPE_ICONS } from '../reportTypes'
import { isFinal } from '../types'
import { FileError, FileQuestion, FileWarning, Loader2, X } from '../../../shared/icons/index'
import { useOpenTabs } from './openTabsStore'
import { Tip } from '../../../shared/components/Tip'

/** One tab per open report. A tab can close only when its report is final. */
export function ReportTabs() {
  const { ids, close } = useOpenTabs()
  const navigate = useNavigate()
  const activeId = useMatch('/reports/:id')?.params.id

  if (ids.length === 0) return null

  function onClose(id: string) {
    if (id === activeId) {
      const i = ids.indexOf(id)
      const next = ids[i + 1] ?? ids[i - 1]
      void navigate(next ? `/reports/${next}` : '/')
    }
    close(id)
  }

  return (
    <nav className="doc-tabs" aria-label="Open reports">
      <ul>
        {ids.map((id) => (
          <ReportTab key={id} id={id} active={id === activeId} onClose={() => onClose(id)} />
        ))}
      </ul>
    </nav>
  )
}

function ReportTab({ id, active, onClose }: { id: string; active: boolean; onClose: () => void }) {
  const report = useReport(id)
  const r = report.data
  const name = r?.filename ?? (report.isError ? 'Report not available' : 'Wait…')
  const done = r ? isFinal(r.status) : report.isError

  let Icon = FileQuestion
  let tone = ''
  if (!done) Icon = Loader2
  else if (r?.status === 'FAILED') [Icon, tone] = [FileError, 'text-danger']
  else if (r?.status === 'REJECTED') [Icon, tone] = [FileWarning, 'text-warning']
  else if (r?.report_type) Icon = TYPE_ICONS[r.report_type]

  return (
    <li className={`doc-tab${active ? ' doc-tab-active' : ''}`}>
      <NavLink to={`/reports/${id}`} className="doc-tab-link">
        <Icon aria-hidden="true" className={`${done ? '' : 'icon-spin'} ${tone}`.trim()} />
        <Tip truncated text={name} className="doc-tab-name">
          {name}
        </Tip>
        {!done && <span className="visually-hidden">, in progress</span>}
      </NavLink>
      {done ? (
        <button type="button" className="doc-tab-close" onClick={onClose} aria-label={`Close ${name}`}>
          <X aria-hidden="true" />
        </button>
      ) : (
        <span
          className="doc-tab-close doc-tab-wait"
          title="You can close this tab when the processing is complete."
          aria-hidden="true"
        />
      )}
    </li>
  )
}
