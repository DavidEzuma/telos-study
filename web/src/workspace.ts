// Everything that drives the dockview workspace: panels, link sets, layouts, snapshots, commands.
import type { AddPanelPositionOptions, DockviewApi, DockviewGroupPanel, IDockviewPanel, SerializedDockview } from 'dockview-react'
import { api } from './api/client'
import { byRecency, DEFAULT_LINK, join, publish, suppress, track, type Location } from './linking'
import { get, isHebrew, refKey, set, setSettings } from './store'
import type { GuideKind, Layout, LayoutMeta, LinkMode, LinkSet, PanelKind, PanelParams, Ref, SearchState, Suggestion, WordKey } from './types'

let dock: DockviewApi
export const setDock = (d: DockviewApi) => { dock = d; track(d) }
export const getDock = () => dock as DockviewApi | undefined

const uid = () => Math.random().toString(36).slice(2, 10)
const TITLES: Record<PanelKind, string> = {
  bible: 'Bible', home: 'Home', newtab: 'New tab', passageGuide: 'Passage Guide', wordStudy: 'Word Study',
  factbook: 'Factbook', search: 'Search', notes: 'Notes', library: 'Library', book: 'Book', info: 'Information', passageList: 'Passage Lists',
  plans: 'Reading Plans', compare: 'Text Comparison', copy: 'Copy Verses', assistant: 'Assistant',
}
const DEFAULT_REF: Ref = { book: 43, chapter: 1 }

export const paramsOf = (p: IDockviewPanel) => (p.params ?? { linkSet: null }) as PanelParams
export const effectiveRef = (p: PanelParams): Ref => p.ref ?? DEFAULT_REF
/** The reference of the most recently active panel that has one. */
export const currentRef = (): Ref =>
  byRecency().map((p) => paramsOf(p).ref).find(Boolean) ?? get().settings.lastRef ?? DEFAULT_REF
/** A set has no state of its own; its "location" is that of its most recently active member. */
export const setRef = (ls: LinkSet): Ref | null =>
  byRecency().filter((p) => paramsOf(p).linkSet === ls).map((p) => paramsOf(p).ref).find(Boolean) ?? null

/** Move a panel and tell its followers (`select` = debounced selection change). */
export function setLocation(panel: IDockviewPanel, loc: Location, reason: 'nav' | 'select' = 'nav') {
  panel.api.updateParameters({ ...paramsOf(panel), ...loc })
  publish(panel.id, reason)
  // Home's "Continue reading": where link set A last went (setSettings debounces the PUT)
  if (loc.ref && paramsOf(panel).linkSet === 'A') setSettings({ lastRef: loc.ref })
}

function plainBible(i: number): string {
  const { bibles, settings } = get()
  const plain = bibles.filter((b) => !b.hasTokens)
  const pick = plain.findIndex((b) => b.id === settings.defaultBible)
  if (pick > 0) plain.unshift(...plain.splice(pick, 1))  // the chosen default first; layouts' 2nd/3rd Bibles follow
  return (plain[i] ?? plain[0] ?? bibles[0])?.id ?? 'BSB'
}
export const defaultBible = () => plainBible(0)
export const originalFor = (book: number) =>
  get().bibles.find((b) => b.hasTokens && isHebrew(b) === book < 40)?.id

function addPanel(kind: PanelKind, params: Partial<PanelParams> = {}, position?: AddPanelPositionOptions) {
  return dock.addPanel({ id: uid(), component: kind, title: TITLES[kind], params: { linkSet: DEFAULT_LINK[kind] ?? null, ...params }, position })
}
const besideActive = (): AddPanelPositionOptions | undefined =>
  dock.activePanel ? { referencePanel: dock.activePanel, direction: 'within' } : undefined

// ---- placement -------------------------------------------------------------
// Where a new panel goes (Logos-like): Bibles tab beside Bibles, tools tab into the group already holding tools,
// a split only happens when both halves stay readable. Shift-click = new column, Ctrl/Cmd-click = new tab
// (both also skip reusing an existing panel of that kind).

export type Placement = 'auto' | 'tab' | 'split'
const MIN_SPLIT = 360
const NON_TOOL = new Set(['bible', 'home', 'newtab'])
let clickMods = { t: -1e9, shift: false, ctrl: false }
if (typeof window !== 'undefined') {
  window.addEventListener('click', (e) => { clickMods = { t: performance.now(), shift: e.shiftKey, ctrl: e.ctrlKey || e.metaKey } }, true)
}
/** The placement asked for by the click that is (just) being handled. */
const requested = (): Placement =>
  performance.now() - clickMods.t > 600 ? 'auto' : clickMods.shift ? 'split' : clickMods.ctrl ? 'tab' : 'auto'

/** Run an open action as if Shift-clicked ('split': new column) or Ctrl-clicked ('tab'): for menu entries. */
export function openWith(mode: 'tab' | 'split', fn: () => void) {
  clickMods = { t: performance.now(), shift: mode === 'split', ctrl: mode === 'tab' }
  fn()
}

const recentPanels = () => [...byRecency(), ...dock.panels]
const splitFits = (g: DockviewGroupPanel) => g.width / 2 >= MIN_SPLIT

/** Position for a new `kind` panel; `newtab` = the active launcher tab it replaces (caller closes it). */
function placeFor(kind: PanelKind, mode: Placement): AddPanelPositionOptions | undefined {
  const active = dock.activePanel
  if (!active) return undefined
  if (mode !== 'split' && active.api.component === 'newtab') return { referencePanel: active, direction: 'within' }
  const isTool = !NON_TOOL.has(kind)
  const home = recentPanels().find((p) => (isTool ? !NON_TOOL.has(p.api.component) : p.api.component === 'bible'))?.group
  if (mode === 'split') return { referenceGroup: home ?? active.group, direction: 'right' }
  if (home) return { referenceGroup: home, direction: 'within' }
  // no group of this sort yet: a tool gets its own column beside the active group when there is room
  return isTool && splitFits(active.group)
    ? { referenceGroup: active.group, direction: 'right' }
    : { referenceGroup: active.group, direction: 'within' }
}

/** Add a panel where placeFor() says, replacing the launcher tab it was opened from. */
function place(kind: PanelKind, params: Partial<PanelParams>, mode: Placement) {
  const active = dock.activePanel
  const position = placeFor(kind, mode)
  const p = addPanel(kind, params, position)
  if (active?.api.component === 'newtab' && position && 'referencePanel' in position && position.referencePanel === active) active.api.close()
  return p
}

/**
 * New Bible panels join link set A (SPEC). With a ref the new panel leads (set A follows it);
 * without one it adopts the most recently active member's location. A launcher tab that spawned it is replaced.
 */
export function openBible(bible = defaultBible(), ref?: Ref | null, position?: AddPanelPositionOptions) {
  const params = { bible, ref: ref ?? currentRef() }
  const p = position ? addPanel('bible', params, position) : place('bible', params, requested())
  if (ref) { publish(p.id); setSettings({ lastRef: ref }) } else join(p.id)
  return p
}

const GUIDE_KIND: Record<GuideKind, PanelKind> = { passage: 'passageGuide', word: 'wordStudy' }

/**
 * Open (or retarget) a guide. An existing one of that kind is reused; with a location it leads its set
 * (e.g. Go box `guide Rom 8` also moves the linked Bibles), without one it pulls from its set.
 */
export function openGuide(kind: GuideKind, loc?: Location) {
  const comp = GUIDE_KIND[kind]
  const mode = requested()
  const existing = mode === 'auto' && byRecency().find((p) => p.api.component === comp)
  if (existing) {
    if (loc) setLocation(existing, loc)
    existing.api.setActive()
    return existing
  }
  const p = place(comp, { ref: kind === 'passage' ? loc?.ref ?? currentRef() : undefined, word: loc?.word }, mode)
  if (loc) publish(p.id); else join(p.id)
  return p
}

/**
 * Open a tool panel (Factbook, Search, Notes, Library, PDF reader, Information, Passage Lists). One of each kind is
 * reused and retargeted with `params` (unless Shift/Ctrl-clicked); a new one is placed by placeFor().
 */
export function openTool(kind: PanelKind, params: Partial<PanelParams> = {}) {
  const mode = requested()
  const existing = mode === 'auto' && byRecency().find((p) => p.api.component === kind)
  if (existing) {
    if (Object.keys(params).length) existing.api.updateParameters({ ...paramsOf(existing), ...params })
    existing.api.setActive()
    return existing
  }
  return place(kind, params, mode)
}
export const openFactbook = (fb?: string) => openTool('factbook', fb ? { fb } : {})
export const openSearch = (search?: Partial<SearchState>) => {
  const cur = dock.panels.find((p) => p.api.component === 'search')
  const prev = (cur && paramsOf(cur).search) ?? { kind: 'bible', q: '' }
  return openTool('search', search ? { search: { ...prev, ...search } } : {})
}
export const openBook = (pdf: number, page = 1) => openTool('book', { pdf, page })
export const openPlans = (plan?: number | 'new') => openTool('plans', plan ? { plan } : {})
/** Text Comparison at a reference (else it keeps its own / pulls from link set A). */
export function openCompare(ref?: Ref) {
  const fresh = !byRecency().some((p) => p.api.component === 'compare')
  const p = openTool('compare', ref ? { ref } : fresh ? { ref: currentRef() } : {})
  if (ref) suppress(p.id)
  return p
}
/** Copy Verses / Visual Copy for a reference list (default: the current reference). */
export function openCopy(copy: Partial<NonNullable<PanelParams['copy']>> = {}) {
  const bible = byRecency().map((p) => (p.api.component === 'bible' ? paramsOf(p).bible : undefined)).find(Boolean)
  return openTool('copy', { copy: { ref: refKey(currentRef()), ...(bible && !get().bibles.find((b) => b.id === bible)?.hasTokens ? { bible } : {}), ...copy } })
}
/** Assistant; `ask` prefills the composer. */
export function openAssistant(ask?: string) {
  const fresh = !byRecency().some((p) => p.api.component === 'assistant')
  return openTool('assistant', { ...(ask ? { ask } : {}), ...(fresh ? { ref: currentRef() } : {}) })
}

/** Ctrl+Shift+R: reverse interlinear on the active BSB panel (else the most recent one). */
export function toggleInterlinear() {
  const p = byRecency().find((x) => x.api.component === 'bible' && paramsOf(x).bible === 'BSB')
  if (p) p.api.updateParameters({ ...paramsOf(p), interlinear: !paramsOf(p).interlinear })
}

/** Ctrl+G: Passage Guide for the active panel's reference. */
export const guideForActive = () =>
  openGuide('passage', { ref: (dock.activePanel && paramsOf(dock.activePanel).ref) ?? currentRef() })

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
 * Go to a reference. Target = the given panel, else the active panel (Bible or passage guide); its link set
 * follows. With none in reach, the most recently active Bible in set A (or a new panel) is used.
 */
export function navigate(ref: Ref, panelId?: string) {
  let target = panelId ? dock.getPanel(panelId) : dock.activePanel
  if (!['bible', 'passageGuide'].includes(target?.api.component ?? '')) {
    const bibles = byRecency().filter((p) => p.api.component === 'bible')
    target = bibles.find((p) => paramsOf(p).linkSet === 'A') ?? bibles[0]
    target?.api.setActive() // asked from Home / a launcher: bring the Bible forward
  }
  if (!target) return void openBible(undefined, ref)
  setLocation(target, { ref, word: undefined })
  setSettings({ lastRef: ref })
}

/**
 * A reference clicked inside a guide opens in the Bible linked to it (same set, or its Follow source),
 * else the usual target. The guide itself is briefly suppressed so it keeps its key.
 */
export function navigateFrom(fromId: string, ref: Ref) {
  const from = dock.getPanel(fromId)
  const ls = from && paramsOf(from).linkSet
  const bible = byRecency().find((p) => p.api.component === 'bible' && p.id !== fromId && ls && ls !== 'follow' && paramsOf(p).linkSet === ls)
  suppress(fromId)
  navigate(ref, bible?.id ?? byRecency().find((p) => p.api.component === 'bible')?.id)
}

export function setPanelLink(panel: IDockviewPanel, linkSet: LinkMode) {
  panel.api.updateParameters({ ...paramsOf(panel), linkSet })
  join(panel.id)
}

/**
 * Word lookup for `word love` / the Word Study key field: a Strong's number is used as is; anything else
 * (English gloss, lemma, transliteration) goes to the Bible-wide /api/lexicon/search, most frequent first.
 */
export async function resolveWord(text: string): Promise<WordKey | null> {
  const q = text.trim()
  const m = /^([GH])0*(\d{1,4})([A-Z]?)$/i.exec(q)
  if (m) return { strongs: `${m[1].toUpperCase()}${m[2]}${m[3].toUpperCase()}` }
  if (!q) return null
  const hit = (await api.lexiconSearch(q, 1).catch(() => []))[0]
  return hit ? { strongs: hit.strongs, lemma: hit.lemma } : null
}

// ---- layouts -------------------------------------------------------------

export const BUILTINS = [
  'Single Bible', 'Two Bibles side by side', 'Bible + Original', 'Study (Bible + guide area)', 'Three columns', 'Reading focus', 'Research', 'Devotional',
]
export const DEFAULT_LAYOUT = BUILTINS[3]

/** Built-in layouts are constructed here by name (keyword match, so backend naming can vary). */
export function buildBuiltin(name: string) {
  const n = name.toLowerCase()
  const ref = currentRef()
  const original = originalFor(ref.book) ?? plainBible(1)
  dock.clear()
  set({ layoutName: name })
  const bible = (id: string, position?: AddPanelPositionOptions, focus?: boolean) =>
    addPanel('bible', { bible: id, ref, ...(focus ? { focus } : {}) }, position)
  const first = bible(plainBible(0), undefined, n.includes('focus'))
  const right = (id: string, of: IDockviewPanel) => bible(id, { referencePanel: of, direction: 'right' })
  if (n.includes('two')) right(plainBible(1), first)
  else if (n.includes('original')) right(original, first)
  else if (n.includes('three')) {
    const third = right(plainBible(2), right(plainBible(1), first))
    for (const p of [first, third]) p.api.setSize({ width: dock.width / 3 })
  } else if (n.includes('study')) {
    // Bible (A) | Passage Guide (A) over Word Study (Follow: the most recently active Bible's selected word)
    const guide = addPanel('passageGuide', { ref }, { referencePanel: first, direction: 'right' })
    addPanel('wordStudy', { linkSet: 'follow' }, { referencePanel: guide, direction: 'below' })
    first.api.setSize({ width: dock.width * 0.5 })
    guide.api.setSize({ height: dock.height * 0.56 })
  } else if (n.includes('research')) {
    // Bible over Information | Search over Factbook (the Factbook follows word selections in set A)
    const search = addPanel('search', { search: { kind: 'bible', q: '' } }, { referencePanel: first, direction: 'right' })
    addPanel('info', {}, { referencePanel: first, direction: 'below' })
    addPanel('factbook', {}, { referencePanel: search, direction: 'below' })
    first.api.setSize({ width: dock.width * 0.5, height: dock.height * 0.64 })
    search.api.setSize({ height: dock.height * 0.5 })
  } else if (n.includes('devotional')) {
    // Home | Bible | Reading plan: today's reading opens in the Bible beside it
    addPanel('home', {}, { referencePanel: first, direction: 'left' }).api.setSize({ width: dock.width * 0.34 })
    addPanel('plans', {}, { referencePanel: first, direction: 'right' }).api.setSize({ width: dock.width * 0.28 })
  }
  first.api.setActive()
}

type SavedPanels = Record<string, { contentComponent?: string; params?: Partial<PanelParams> }>

/** Layouts keep linkSet only where it differs from the kind's default (Logos writes LinkSetIndex the same way). */
export function serialize(name: string): Layout {
  const workspace = dock.toJSON()
  for (const p of Object.values(workspace.panels as SavedPanels)) {
    if (p.params && p.params.linkSet === (DEFAULT_LINK[p.contentComponent ?? ''] ?? null)) delete p.params.linkSet
  }
  // per-set refs are no longer kept (each panel owns its location); empty keeps the stored shape
  return { name, workspace, linkSets: { A: null, B: null, C: null } }
}

export function applyLayout(l: Layout | undefined, name: string | null) {
  try {
    if (!l?.workspace) throw new Error('no workspace')
    const ws = structuredClone(l.workspace) as SerializedDockview
    for (const p of Object.values(ws.panels as SavedPanels)) {
      const params = (p.params ??= {})
      if (!('linkSet' in params)) params.linkSet = DEFAULT_LINK[p.contentComponent ?? ''] ?? null
      // Phase 1 layouts kept the location per set, not per panel
      const old = params.linkSet && params.linkSet !== 'follow' ? l.linkSets?.[params.linkSet] : null
      if (old && p.contentComponent === 'bible') params.ref = old
    }
    set({ layoutName: name })
    dock.fromJSON(ws)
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
  // built-ins the backend has not seeded (e.g. Research, added in Phase 3) are listed too; they are built by name
  const missing = BUILTINS.filter((name) => !list.some((l) => l.name.toLowerCase() === name.toLowerCase()))
  list = [...missing.map((name) => ({ name, builtin: true, pinned: false, updated: null })), ...list]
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
  const tool = isToolCommand(q) && TOOL_COMMAND.exec(q)
  if (tool) {
    const [, cmd, arg = ''] = tool
    const c = cmd.toLowerCase()
    if (c === 'search' || c === 'find') return openSearch(arg ? { q: arg } : undefined), true
    if (c === 'factbook' || c === 'fb') {
      if (!arg) return openFactbook(), true
      const hit = (await api.factbookSuggest(arg))[0]
      return !!hit && (openFactbook(hit.key), true)
    }
    if (c === 'ask' || c === 'assistant') return openAssistant(arg || undefined), true
    if (c === 'compare') {
      const p = arg ? await api.parse(arg) : null
      return !(p && !p.ok) && (openCompare(p?.ok ? p.ref : undefined), true)
    }
    if (c === 'copy' || c === 'visual') {
      if (arg && !(await api.parse(arg.split(/[;,]/)[0])).ok) return false
      return openCopy({ ...(arg ? { ref: arg } : {}), image: c === 'visual' }), true
    }
    if (c === 'plans' || c === 'plan') return openPlans(), true
    openTool(c === 'notes' ? 'notes' : c === 'library' ? 'library' : c === 'info' ? 'info' : 'passageList')
    return true
  }
  const guide = GUIDE_COMMAND.exec(q)
  if (guide) {
    if (/^(word|wordstudy|word\s+study)$/i.test(guide[1])) {
      const word = await resolveWord(guide[2])
      return !!word && (openGuide('word', { word }), true)
    }
    const p = await api.parse(guide[2])
    return p.ok && (openGuide('passage', { ref: p.ref }), true)
  }
  const parsed = await api.parse(q)
  if (!parsed.ok) return false
  navigate(parsed.ref, panelId)
  return true
}

/** `guide|passage guide|study <ref>` and `word|wordstudy|word study <G26|H2617|love>`. */
export const GUIDE_COMMAND = /^(passage\s+guide|guide|study|word\s+study|wordstudy|word)\s+(.+)$/i
/**
 * `search|find <q>`, `factbook|fb <q>`, `compare <ref>`, `copy <refs>`, `visual <refs>`, `ask <question>` (argument optional),
 * and the bare panel names `notes`, `library`, `info`, `lists`, `plans`, `assistant`.
 */
export const TOOL_COMMAND = /^(search|find|factbook|fb|notes|library|info|lists|plans?|compare|copy|visual|ask|assistant)(?:\s+(.+))?$/i
export const isToolCommand = (q: string) => {
  const m = TOOL_COMMAND.exec(q.trim())
  return !!m && (!m[2] || /^(search|find|factbook|fb|compare|copy|visual|ask)$/i.test(m[1]))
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
    case 'wordstudy': if (a.strongs) return openGuide('word', { word: { strongs: a.strongs } }), true; break
    case 'complete': if (a.text) return a.text
  }
  return runCommand(s.label, panelId) // unknown action type: treat the label as typed text
}
