// Everything that drives the dockview workspace: panels, link sets, layouts, snapshots, commands.
import type { AddPanelPositionOptions, DockviewApi, DockviewGroupPanel, IDockviewPanel, SerializedDockview } from 'dockview-react'
import { api } from './api/client'
import { get, isHebrew, set, setSettings } from './store'
import type { Layout, LayoutMeta, LinkSet, LinkSets, PanelKind, PanelParams, Ref, Suggestion } from './types'

let dock: DockviewApi
export const setDock = (d: DockviewApi) => { dock = d }
export const getDock = () => dock as DockviewApi | undefined

const uid = () => Math.random().toString(36).slice(2, 10)
const TITLES: Record<PanelKind, string> = { bible: 'Bible', home: 'Home', newtab: 'New tab' }
const DEFAULT_REF: Ref = { book: 43, chapter: 1 }

export const paramsOf = (p: IDockviewPanel) => (p.params ?? { linkSet: null }) as PanelParams
export const effectiveRef = (p: PanelParams): Ref =>
  (p.linkSet && get().linkSets[p.linkSet]) || p.ref || DEFAULT_REF
export const currentRef = (): Ref => get().linkSets.A ?? get().settings.lastRef ?? DEFAULT_REF
const setLinkRef = (ls: LinkSet, ref: Ref) => set((s) => ({ linkSets: { ...s.linkSets, [ls]: ref } }))

function plainBible(i: number): string {
  const { bibles } = get()
  const plain = bibles.filter((b) => !b.hasTokens)
  return (plain[i] ?? plain[0] ?? bibles[0])?.id ?? 'BSB'
}
export const defaultBible = () => plainBible(0)
export const originalFor = (book: number) =>
  get().bibles.find((b) => b.hasTokens && isHebrew(b) === book < 40)?.id

function addPanel(kind: PanelKind, params: Partial<PanelParams> = {}, position?: AddPanelPositionOptions) {
  return dock.addPanel({ id: uid(), component: kind, title: TITLES[kind], params: { linkSet: null, ...params }, position })
}
const besideActive = (): AddPanelPositionOptions | undefined =>
  dock.activePanel ? { referencePanel: dock.activePanel, direction: 'within' } : undefined

/** New Bible panels join link set A (SPEC). A launcher tab that spawned it is replaced. */
export function openBible(bible = defaultBible(), ref?: Ref | null, position?: AddPanelPositionOptions) {
  const active = dock.activePanel
  const at = ref ?? currentRef()
  if (ref || !get().linkSets.A) setLinkRef('A', at)
  const p = addPanel('bible', { bible, linkSet: 'A', ref: at }, position ?? besideActive())
  if (!position && active?.api.component === 'newtab') active.api.close()
  if (ref) setSettings({ lastRef: ref })
  return p
}

export function openHome() {
  const existing = dock.panels.find((p) => p.api.component === 'home')
  if (existing) existing.api.setActive()
  else addPanel('home', {}, besideActive())
}

export function newTab(group?: DockviewGroupPanel) {
  addPanel('newtab', {}, group ? { referenceGroup: group, direction: 'within' } : besideActive())
}

export const closeActive = () => dock.activePanel?.api.close()

/**
 * Go to a reference. Target = the given panel, else the active panel; a linked panel moves its
 * whole link set, an unlinked one moves alone. With no Bible panel in reach, set A (or a new panel) is used.
 */
export function navigate(ref: Ref, panelId?: string) {
  const biblePanels = dock.panels.filter((p) => p.api.component === 'bible')
  let target = panelId ? dock.getPanel(panelId) : dock.activePanel
  if (target?.api.component !== 'bible') {
    target = biblePanels.find((p) => paramsOf(p).linkSet === 'A') ?? biblePanels[0]
    target?.api.setActive() // asked from Home / a launcher: bring the Bible forward
  }
  if (!target) return void openBible(undefined, ref)
  const p = paramsOf(target)
  if (p.linkSet) setLinkRef(p.linkSet, ref)
  else target.api.updateParameters({ ...p, ref })
  setSettings({ lastRef: ref })
}

export function setPanelLink(panel: IDockviewPanel, linkSet: LinkSet | null) {
  const p = paramsOf(panel)
  const ref = effectiveRef(p)
  if (linkSet && !get().linkSets[linkSet]) setLinkRef(linkSet, ref)
  panel.api.updateParameters({ ...p, linkSet, ref })
}

// ---- layouts -------------------------------------------------------------

export const BUILTINS = ['Single Bible', 'Two Bibles side by side', 'Bible + Original', 'Study (Bible + guide area)', 'Three columns', 'Reading focus']
export const DEFAULT_LAYOUT = BUILTINS[3]

/** Built-in layouts are constructed here by name (keyword match, so backend naming can vary). */
export function buildBuiltin(name: string) {
  const n = name.toLowerCase()
  const ref = currentRef()
  const original = originalFor(ref.book) ?? plainBible(1)
  dock.clear()
  set({ linkSets: { A: ref, B: null, C: null }, layoutName: name })
  const bible = (id: string, position?: AddPanelPositionOptions, focus?: boolean) =>
    addPanel('bible', { bible: id, linkSet: 'A', ref, ...(focus ? { focus } : {}) }, position)
  const first = bible(plainBible(0), undefined, n.includes('focus'))
  const right = (id: string, of: IDockviewPanel) => bible(id, { referencePanel: of, direction: 'right' })
  if (n.includes('two')) right(plainBible(1), first)
  else if (n.includes('original')) right(original, first)
  else if (n.includes('three')) {
    const third = right(plainBible(2), right(plainBible(1), first))
    for (const p of [first, third]) p.api.setSize({ width: dock.width / 3 })
  } else if (n.includes('study')) {
    // "guide area": original text now, the launcher tab below is where Phase 2 guides will open
    const o = right(original, first)
    addPanel('newtab', {}, { referencePanel: o, direction: 'below' })
    first.api.setSize({ width: dock.width * 0.56 })
  }
  first.api.setActive()
}

export const serialize = (name: string): Layout => ({ name, workspace: dock.toJSON(), linkSets: get().linkSets })

export function applyLayout(l: Layout | undefined, name: string | null) {
  try {
    if (!l?.workspace) throw new Error('no workspace')
    const saved: Partial<LinkSets> = l.linkSets ?? {}
    set({ linkSets: { A: saved.A ?? null, B: saved.B ?? null, C: saved.C ?? null }, layoutName: name })
    dock.fromJSON(l.workspace as SerializedDockview)
    if (!dock.totalPanels) throw new Error('empty')
  } catch {
    buildBuiltin(name ?? DEFAULT_LAYOUT)
  }
}

export async function loadLayout(name: string) {
  applyLayout(await api.layout(name).catch(() => undefined), name)
}

export async function refreshLayouts() {
  let list: LayoutMeta[] = await api.layouts()
  if (!list.some((l) => l.builtin))
    list = [...BUILTINS.map((name) => ({ name, builtin: true, pinned: false, updated: null })), ...list]
  set({ layouts: list })
}

export async function saveLayout(name: string) {
  await api.putLayout(serialize(name))
  set({ layoutName: name })
  await refreshLayouts()
}

export async function renameLayout(from: string, to: string) {
  await api.putLayout({ ...(await api.layout(from)), name: to })
  await api.deleteLayout(from)
  if (get().layoutName === from) set({ layoutName: to })
  await refreshLayouts()
}

export async function deleteLayout(name: string) {
  await api.deleteLayout(name)
  await refreshLayouts()
}

/** Pin lives on the layout row in the backend; the list updates at once and is re-read afterwards. */
export async function togglePin(name: string) {
  const pinned = !get().layouts.find((l) => l.name === name)?.pinned
  set((s) => ({ layouts: s.layouts.map((l) => (l.name === name ? { ...l, pinned } : l)) }))
  const l = await api.layout(name)
  await api.putLayout({ name, workspace: l.workspace, linkSets: l.linkSets, pinned })
  await refreshLayouts()
}

export function snapshot(keepalive = false) {
  if (dock?.totalPanels) api.snapshot(serialize('Snapshot'), keepalive).catch(() => {})
}

/** Restore the newest auto-snapshot; false when there is none. */
export async function restoreLast(): Promise<boolean> {
  const snaps = await api.snapshots().catch(() => [])
  const newest = [...snaps].sort((a, b) => b.created.localeCompare(a.created))[0]
  if (!newest) return false
  applyLayout(await api.getSnapshot(newest.id).catch(() => undefined), null)
  return true
}

// ---- Go box commands -------------------------------------------------------

/** Free text: layout name, `open <bible> [ref]`, bare bible id, or a reference. False if not understood. */
export async function runCommand(text: string, panelId?: string): Promise<boolean> {
  const q = text.trim()
  if (!q) return false
  const { layouts, bibles } = get()
  const lower = q.toLowerCase()
  const layout = layouts.find((l) => [lower, lower.replace(/^(open|load|layout)\s+/, '')].includes(l.name.toLowerCase()))
  if (layout) return loadLayout(layout.name).then(() => true)
  const m = /^(?:open\s+)?(\S+)(?:\s+(?:to\s+)?(.+))?$/i.exec(q)
  const bible = m && bibles.find((b) => b.id.toLowerCase() === m[1].toLowerCase())
  if (bible && (m[2] || /^open\s/i.test(q) || lower === bible.id.toLowerCase())) {
    const parsed = m[2] ? await api.parse(m[2]) : null
    if (parsed && !parsed.ok) return false
    openBible(bible.id, parsed?.ref)
    return true
  }
  const parsed = await api.parse(q)
  if (!parsed.ok) return false
  navigate(parsed.ref, panelId)
  return true
}

/**
 * Run a /api/suggest item by its action type. Returns true when done, false when it failed,
 * or a string when the suggestion only completes the input (e.g. "open KJV ").
 */
export async function runSuggestion(s: Suggestion, panelId?: string): Promise<boolean | string> {
  const a = s.action ?? {}
  switch (a.type) {
    case 'goto': if (a.ref) return navigate(a.ref, panelId), true; break
    case 'open': if (a.bible) return openBible(a.bible, a.ref), true; break
    case 'layout': return loadLayout(a.name ?? s.label).then(() => true)
    case 'complete': if (a.text) return a.text
  }
  return runCommand(s.label, panelId) // unknown action type: treat the label as typed text
}
