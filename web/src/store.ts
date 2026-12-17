import { useSyncExternalStore } from 'react'
import { create } from 'zustand'
import { api } from './api/client'
import type { Bible, Book, HighlightStyle, LayoutMeta, Notebook, Ref, Settings } from './types'

export type Flyout = 'bibles' | 'layouts' | 'guides' | 'settings' | null

type State = {
  settings: Settings
  bibles: Bible[]
  books: Book[]
  layouts: LayoutMeta[]
  layoutName: string | null
  flyout: Flyout
  go: { open: boolean; panelId?: string }
  activeKind: string | null
  styles: HighlightStyle[]
  notebooks: Notebook[]
  /** bumped after any highlight/note change so every Bible panel repaints its chapter */
  marks: number
  /** the word the Info panel follows (hovered/selected in a Bible panel) */
  /** word: the hovered text, for English Bibles without an alignment (matched to the BSB on the server) */
  infoWord: { bible: string; ref: Ref; pos: number; word?: string } | null
}

export const useStore = create<State>(() => ({
  settings: { theme: 'system', railWide: false, reducedMotion: 'system' },
  bibles: [],
  books: [],
  layouts: [],
  layoutName: null,
  flyout: null,
  go: { open: false },
  activeKind: null,
  styles: [],
  notebooks: [],
  marks: 0,
  infoWord: null,
}))
export const get = useStore.getState
export const set = useStore.setState

export const bumpMarks = () => set((s) => ({ marks: s.marks + 1 }))
export const loadStyles = () => api.styles().then((styles) => set({ styles })).catch(() => {})
export const loadNotebooks = () => api.notebooks().then((notebooks) => set({ notebooks })).catch(() => {})
/** Most recently used styles first, padded with the palette order; [0] is what H applies. */
export function recentStyles(n = 6): HighlightStyle[] {
  const { styles, settings } = get()
  const ids = [...(settings.recentStyles ?? []), ...styles.map((s) => s.id)]
  return [...new Set(ids)].map((id) => styles.find((s) => s.id === id)).filter((s): s is HighlightStyle => !!s).slice(0, n)
}
export const touchStyle = (id: number) =>
  setSettings({ recentStyles: [id, ...(get().settings.recentStyles ?? []).filter((x) => x !== id)].slice(0, 12) })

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

/** Display form (`John 3:16–18`, `Gen 1–3`); `dash: '-'` gives the form the backend parser reads. */
export function fmtRef(ref: Ref | null | undefined, books = get().books, verse = true, dash = '–'): string {
  if (!ref) return ''
  const b = books[ref.book - 1]
  let s = `${b?.name ?? '?'} ${ref.chapter}`
  if (!verse) return s
  if (ref.verse) s += ':' + ref.verse
  const ec = ref.endChapter && ref.endChapter !== ref.chapter ? ref.endChapter : 0
  if (ec) s += dash + ec + (ref.endVerse ? ':' + ref.endVerse : '')
  else if (ref.endVerse && ref.endVerse !== ref.verse) s += dash + ref.endVerse
  return s
}
export const refKey = (ref: Ref) => fmtRef(ref, get().books, true, '-')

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
