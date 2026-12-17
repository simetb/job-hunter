import '@fontsource-variable/instrument-sans'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import { api } from './api'
import './index.css'

// En la ventana propia, los enlaces se abren en el navegador habitual, donde están las sesiones de la persona.
if (new URLSearchParams(window.location.search).has('ventana')) {
  document.addEventListener('click', (e) => {
    const enlace = e.target instanceof Element && e.target.closest<HTMLAnchorElement>('a[target=_blank]')
    if (!enlace) return
    e.preventDefault()
    api.abrirEnlace(enlace.href).catch(() => window.open(enlace.href, '_blank', 'noopener'))
  })
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
