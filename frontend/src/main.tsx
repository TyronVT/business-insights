import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import 'react-day-picker/style.css'
import './index.css'
import { TooltipLayer } from './shared/components/Tip'

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <TooltipLayer>
        <App />
      </TooltipLayer>
    </QueryClientProvider>
  </StrictMode>,
)
