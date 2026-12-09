import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'

const SPLASH_MS = 1900
const SPLASH_FADE_MS = 480

const root = document.getElementById('root')
if (!root) throw new Error('Root element was not found.')

root.setAttribute('inert', '')
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
hideSplash(root)

function hideSplash(appRoot: HTMLElement) {
  const splash = document.getElementById('splash')
  if (!splash) {
    appRoot.removeAttribute('inert')
    return
  }

  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const minimum = reduceMotion ? 250 : SPLASH_MS
  const wait = Math.max(0, minimum - performance.now())

  window.setTimeout(() => {
    const reveal = () => {
      if (!splash.isConnected) return
      splash.remove()
      appRoot.removeAttribute('inert')
    }

    if (reduceMotion) {
      reveal()
      return
    }

    splash.classList.add('splash-leave')
    splash.addEventListener('animationend', reveal, { once: true })
    window.setTimeout(reveal, SPLASH_FADE_MS)
  }, wait)
}
