import '@fontsource-variable/instrument-sans'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import { api } from './api'
import './index.css'

// In the app's own window, links open in the usual browser, where the user's sessions live.
if (new URLSearchParams(window.location.search).has('window')) {
  document.addEventListener('click', (e) => {
    const link = e.target instanceof Element && e.target.closest<HTMLAnchorElement>('a[target=_blank]')
    if (!link) return
    e.preventDefault()
    api.openLink(link.href).catch(() => window.open(link.href, '_blank', 'noopener'))
  })
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
