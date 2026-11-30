import { BrowserRouter, Link, Route, Routes } from 'react-router'
import { StartPanel } from './features/reports/home/StartPanel'
import { AppShell } from './features/reports/layout/AppShell'
import { ReportView } from './features/reports/detail/ReportView'
import { EmptyState } from './shared/components/States'
import { ProblemArt } from './shared/icons/illustrations'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppShell />}>
          <Route index element={<StartPanel />} />
          <Route path="reports/:id" element={<ReportView />} />
          <Route
            path="*"
            element={
              <div className="page">
                <EmptyState title="The page is not available." art={<ProblemArt />}>
                  <Link to="/">Go to the start page</Link>
                </EmptyState>
              </div>
            }
          />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
