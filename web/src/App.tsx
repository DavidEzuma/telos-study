import type { DockviewApi } from 'dockview-react'
import { MotionConfig } from 'motion/react'
import { useEffect, useState } from 'react'
import { api, usingMock } from './api/client'
import { Dock } from './shell/Dock'
import { GoBox } from './shell/GoBox'
import { Rail } from './shell/Rail'
import { loadNotebooks, loadStyles, openGo, set, useMedia, useReducedMotion, useStore } from './store'
import {
  buildBuiltin, closeActive, DEFAULT_LAYOUT, guideForActive, newTab, openAssistant, openCompare, openCopy, openPlans, openSearch, refreshLayouts,
  restoreLast, setDock, snapshot, toggleInterlinear,
} from './workspace'

const SNAPSHOT_EVERY = 5 * 60 * 1000

function onReady(dock: DockviewApi) {
  setDock(dock)
  dock.onDidActivePanelChange(() => set({ activeKind: dock.activePanel?.api.component ?? null }))
  // "Restore last session" is the default start; first run falls back to the Study built-in.
  restoreLast().then((ok) => { if (!ok) buildBuiltin(DEFAULT_LAYOUT) })
}

export function App() {
  const [boot, setBoot] = useState<'loading' | 'ready' | 'error'>('loading')
  const theme = useStore((s) => s.settings.theme)
  const layoutName = useStore((s) => s.layoutName)
  const dark = useMedia('(prefers-color-scheme: dark)')
  const rm = useReducedMotion()

  useEffect(() => {
    document.documentElement.dataset.theme = theme === 'system' ? (dark ? 'dark' : 'light') : theme
  }, [theme, dark])
  useEffect(() => { document.documentElement.dataset.rm = String(rm) }, [rm])

  useEffect(() => {
    if (boot !== 'loading') return
    Promise.all([api.settings(), api.bibles(), api.books()])
      .then(([settings, bibles, books]) => {
        set((s) => ({ settings: { ...s.settings, ...settings }, bibles, books }))
        return Promise.all([refreshLayouts().catch(() => {}), loadStyles(), loadNotebooks()])
      })
      .then(() => setBoot('ready'), () => setBoot('error'))
  }, [boot])

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const k = e.key.toLowerCase()
      const hit = (e.ctrlKey || e.metaKey) && e.shiftKey && !e.altKey
        ? k === 'f' ? () => openSearch() : k === 'r' ? toggleInterlinear
          // Ctrl+Shift+C with a Bible selection is handled (and stopped) by that Bible panel first
          : k === 'c' ? () => openCopy() : k === 'a' ? () => openAssistant() : k === 'e' ? () => openCompare() : k === 'l' ? () => openPlans() : null
        : (e.ctrlKey || e.metaKey) && !e.altKey
          ? k === 'k' ? openGo : k === 'w' ? closeActive : k === 't' ? newTab : k === 'g' ? guideForActive : null
          : e.altKey && k === 'd' ? openGo : null
      if (!hit) return
      e.preventDefault()
      hit()
    }
    const leave = () => snapshot(true)
    const every = setInterval(snapshot, SNAPSHOT_EVERY)
    window.addEventListener('keydown', key)
    window.addEventListener('beforeunload', leave)
    return () => {
      clearInterval(every)
      window.removeEventListener('keydown', key)
      window.removeEventListener('beforeunload', leave)
    }
  }, [])

  // While loading, stay blank: the launch screen has just faded to this background, so the app appears next.
  if (boot === 'loading') return <div className="boot" />
  if (boot === 'error')
    return (
      <div className="boot">
        <span className="brand-mark large">τ</span>
        <p>Telos could not reach its library service.</p>
        <button className="btn" onClick={() => setBoot('loading')}>Try again</button>
      </div>
    )

  return (
    <MotionConfig reducedMotion={rm ? 'always' : 'never'}>
      <div className="app">
        <Rail />
        <div className="main">
          <header className="topbar">
            <div className="topbar-side"><span className="topbar-layout" title="Current layout">{layoutName ?? 'Restored session'}</span></div>
            <GoBox />
            <div className="topbar-side end">{usingMock && <span className="chip plain">Mock data</span>}</div>
          </header>
          <div className="dock-wrap"><Dock onReady={onReady} /></div>
        </div>
      </div>
    </MotionConfig>
  )
}
