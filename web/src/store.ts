import { useSyncExternalStore } from 'react'
import { create } from 'zustand'
import { api } from './api/client'
import type { Bible, Book, LayoutMeta, LinkSets, Ref, Settings } from './types'

export type Flyout = 'bibles' | 'layouts' | 'settings' | null

type State = {
  settings: Settings
  bibles: Bible[]
  books: Book[]
  layouts: LayoutMeta[]
  linkSets: LinkSets
  layoutName: string | null
  flyout: Flyout
  go: { open: boolean; panelId?: string }
  activeKind: string | null
}

export const useStore = create<State>(() => ({
  settings: { theme: 'system', railWide: false, reducedMotion: 'system' },
  bibles: [],
  books: [],
  layouts: [],
  linkSets: { A: null, B: null, C: null },
  layoutName: null,
  flyout: null,
  go: { open: false },
  activeKind: null,
}))
export const get = useStore.getState
export const set = useStore.setState

// Settings: applied locally at once, PUT (merge) to the backend shortly after.
let pending: Partial<Settings> = {}
let timer = 0
export function setSettings(patch: Partial<Settings>) {
  set((s) => ({ settings: { ...s.settings, ...patch } }))
  pending = { ...pending, ...patch }
  clearTimeout(timer)
  timer = window.setTimeout(() => {
    api.putSettings(pending).catch(() => {})
    pending = {}
  }, 400)
}

export const openGo = (panelId?: string) => set({ go: { open: true, panelId }, flyout: null })
export const closeGo = () => set({ go: { open: false } })
export const setFlyout = (flyout: Flyout) => set({ flyout })

export function fmtRef(ref: Ref | null | undefined, books = get().books, verse = true): string {
  if (!ref) return ''
  const b = books[ref.book - 1]
  return `${b?.name ?? '?'} ${ref.chapter}${verse && ref.verse ? ':' + ref.verse : ''}`
}

export const isHebrew = (b?: Bible) => !!b && (/^h/i.test(b.language) || /HOT/i.test(b.id))

export function useMedia(query: string): boolean {
  return useSyncExternalStore(
    (cb) => {
      const m = matchMedia(query)
      m.addEventListener('change', cb)
      return () => m.removeEventListener('change', cb)
    },
    () => matchMedia(query).matches,
  )
}

/** True when motion should be instant: the setting wins, otherwise the OS preference. */
export function useReducedMotion(): boolean {
  const pref = useStore((s) => s.settings.reducedMotion)
  const sys = useMedia('(prefers-reduced-motion: reduce)')
  return pref === 'on' || (pref === 'system' && sys)
}
