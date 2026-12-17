import type {
  Bible, Book, Chapter, FactbookReport, FactbookSuggestion, GuideDesc, GuideKind, Highlight, HighlightStyle, Interlinear, Layout, LayoutMeta,
  Lexicon, LexiconHit, Note, Notebook, ParseResult, PassageList, PassageListMeta, PdfPage, Ref, RefItem, Resource, SearchResult, SearchState, SectionData,
  Settings, SnapshotMeta, Suggestion, SyncStatus, WordInfo,
  AssistantStatus, Comparison, ConversationMeta, CopyOpts, CopyResult, HomeData, Plan, PlanGroups, PlanSession, PlanTemplate,
} from '../types'

// Token handoff (SPEC): launcher opens /?t=<token>; keep it in sessionStorage, strip it from the URL.
const KEY = 'telos-token'
const fromUrl = new URLSearchParams(location.search).get('t')
if (fromUrl) {
  sessionStorage.setItem(KEY, fromUrl)
  const u = new URL(location.href)
  u.searchParams.delete('t')
  history.replaceState(null, '', u)
}
const token = () => sessionStorage.getItem(KEY) ?? (import.meta.env.DEV ? 'dev' : '')

// `vite --mode mock` swaps the network for an in-browser mock; never bundled in a normal build.
const mock = import.meta.env.MODE === 'mock' ? (await import('./mock')).handle : null
export const usingMock = !!mock

async function req<T>(method: string, path: string, body?: unknown, keepalive = false, signal?: AbortSignal): Promise<T> {
  if (mock) return mock(method, path, body) as Promise<T>
  const r = await fetch('/api' + path, {
    method,
    keepalive,
    signal,
    headers: { 'X-Telos-Token': token(), ...(body ? { 'Content-Type': 'application/json' } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!r.ok) {
    // FastAPI puts a readable reason in `detail` (e.g. 400 "No text for …"); keep the status for callers
    const detail = await r.json().then((j) => (typeof j?.detail === 'string' ? j.detail : ''), () => '')
    throw Object.assign(new Error(detail || `${method} ${path} → ${r.status}`), { status: r.status })
  }
  return (r.status === 204 ? undefined : await r.json()) as T
}

const q = encodeURIComponent
// Library content is read-only, so chapters and lexicon entries are cached for the session.
const chapters = new Map<string, Promise<Chapter>>()
const lexicon = new Map<string, Promise<Lexicon>>()
function cached<T>(map: Map<string, Promise<T>>, key: string, load: () => Promise<T>) {
  let p = map.get(key)
  if (!p) {
    p = load()
    map.set(key, p)
    p.catch(() => map.delete(key))
  }
  return p
}

let dayQueue: Promise<unknown> = Promise.resolve()

export const api = {
  bibles: () => req<Bible[]>('GET', '/bibles'),
  books: () => req<Book[]>('GET', '/books'),
  parse: (text: string) => req<ParseResult>('GET', `/parse?q=${q(text)}`),
  suggest: (text: string) => req<Suggestion[]>('GET', `/suggest?q=${q(text)}`),
  chapter: (bible: string, book: number, chapter: number) =>
    cached(chapters, `${bible}/${book}/${chapter}`, () =>
      req<Chapter>('GET', `/chapter?bible=${q(bible)}&book=${book}&chapter=${chapter}`)),
  lexiconSearch: (text: string, limit = 10, signal?: AbortSignal) =>
    req<LexiconHit[]>('GET', `/lexicon/search?q=${q(text)}&limit=${limit}`, undefined, false, signal),
  lexicon: (strongs: string) => cached(lexicon, strongs, () => req<Lexicon>('GET', `/lexicon/${q(strongs)}`)),
  layouts: () => req<LayoutMeta[]>('GET', '/layouts'),
  layout: (name: string) => req<Layout>('GET', `/layouts/${q(name)}`),
  putLayout: (l: Layout) => req<unknown>('PUT', `/layouts/${q(l.name)}`, l),
  deleteLayout: (name: string) => req<void>('DELETE', `/layouts/${q(name)}`),
  snapshot: (l: Layout, keepalive = false) => req<unknown>('POST', '/snapshots', l, keepalive),
  snapshots: () => req<SnapshotMeta[]>('GET', '/snapshots'),
  getSnapshot: (id: number | string) => req<Layout>('GET', `/snapshots/${q(String(id))}`),
  settings: () => req<Partial<Settings>>('GET', '/settings'),
  // guides: never cached (SPEC: no cross-key cache); callers pass an AbortSignal so a key change cancels them
  guide: (kind: GuideKind, key: string, signal?: AbortSignal) =>
    req<GuideDesc>('GET', `/guide/${kind}?key=${q(key)}`, undefined, false, signal),
  section: (kind: GuideKind, id: string, key: string, offset = 0, signal?: AbortSignal) =>
    req<SectionData>('GET', `/guide/${kind}/section/${q(id)}?key=${q(key)}&offset=${offset}`, undefined, false, signal),
  xrefs: (ref: string, offset: number, limit = 5) =>
    req<{ items: RefItem[]; total: number; more: boolean }>('GET', `/xrefs?ref=${q(ref)}&offset=${offset}&limit=${limit}`),
  putSettings: (patch: Partial<Settings>) => req<unknown>('PUT', '/settings', patch),

  // ---- Phase 3 ----
  factbookSuggest: (text: string, signal?: AbortSignal) =>
    req<FactbookSuggestion[]>('GET', `/factbook/suggest?q=${q(text)}`, undefined, false, signal),
  factbook: (key: string, lens?: string, signal?: AbortSignal) =>
    req<FactbookReport>('GET', `/factbook/${q(key)}${lens ? `?lens=${q(lens)}` : ''}`, undefined, false, signal),
  factbookSection: (key: string, id: string, offset: number, signal?: AbortSignal) =>
    req<SectionData>('GET', `/factbook/${q(key)}/section/${q(id)}?offset=${offset}&limit=50`, undefined, false, signal),
  search: (s: SearchState, offset = 0, signal?: AbortSignal) => {
    const p = new URLSearchParams({ kind: s.kind, q: s.q, offset: String(offset), limit: '50' })
    if (s.bibles?.length && s.kind !== 'books') p.set('bible', s.bibles.join(','))
    if (s.range && s.kind !== 'books') p.set('range', s.range)
    if (s.view === 'aligned' && s.parallel?.length) p.set('parallel', s.parallel.join(','))
    return req<SearchResult>('GET', `/search?${p}`, undefined, false, signal)
  },
  passageLists: () => req<PassageListMeta[]>('GET', '/passage-lists'),
  passageList: (id: number) => req<PassageList>('GET', `/passage-lists/${id}`),
  createPassageList: (body: { name: string; items?: { ref: Ref | string }[]; search?: Partial<SearchState> & { bible?: string } }) =>
    req<PassageList>('POST', '/passage-lists', body),
  putPassageList: (id: number, body: Partial<Pick<PassageList, 'name' | 'items'>>) => req<PassageList>('PUT', `/passage-lists/${id}`, body),
  deletePassageList: (id: number) => req<void>('DELETE', `/passage-lists/${id}`),
  highlights: (bible: string, book: number, chapter: number) =>
    req<Highlight[]>('GET', `/highlights?bible=${q(bible)}&book=${book}&chapter=${chapter}`),
  addHighlight: (body: { style: number; ref: Ref; bible?: string | null; startWord?: number; endWord?: number }) =>
    req<Highlight>('POST', '/highlights', body),
  deleteHighlight: (id: number) => req<void>('DELETE', `/highlights/${id}`),
  styles: () => req<HighlightStyle[]>('GET', '/highlight-styles'),
  addStyle: (body: Omit<HighlightStyle, 'id'>) => req<HighlightStyle>('POST', '/highlight-styles', body),
  putStyle: (id: number, body: Partial<HighlightStyle>) => req<HighlightStyle>('PUT', `/highlight-styles/${id}`, body),
  deleteStyle: (id: number) => req<void>('DELETE', `/highlight-styles/${id}`),
  notes: (f: { ref?: string; notebook?: number; q?: string } = {}) => {
    const p = new URLSearchParams()
    for (const [k, v] of Object.entries(f)) if (v != null && v !== '') p.set(k, String(v))
    return req<Note[]>('GET', `/notes?${p}`)
  },
  note: (id: number) => req<Note>('GET', `/notes/${id}`),
  addNote: (body: NoteBody) => req<Note>('POST', '/notes', body),
  putNote: (id: number, body: Partial<NoteBody>) => req<Note>('PUT', `/notes/${id}`, body),
  deleteNote: (id: number) => req<void>('DELETE', `/notes/${id}`),
  notebooks: () => req<Notebook[]>('GET', '/notebooks'),
  addNotebook: (body: { name: string; palette?: string | null }) => req<Notebook>('POST', '/notebooks', body),
  putNotebook: (id: number, body: Partial<Notebook>) => req<Notebook>('PUT', `/notebooks/${id}`, body),
  deleteNotebook: (id: number) => req<void>('DELETE', `/notebooks/${id}`),
  library: () => req<Resource[]>('GET', '/library'),
  importPdf: (path: string, title?: string) => req<Resource & { refs: number }>('POST', '/library/import', { path, title: title || undefined }),
  deletePdf: (id: number) => req<void>('DELETE', `/library/${id}`),
  pdfPage: (id: number, page: number) => req<PdfPage>('GET', `/library/${id}/page/${page}`),
  /** URL for an <iframe>: the token travels as ?t= (headers cannot be set there). */
  pdfFile: (id: number, page: number) => `/api/library/${id}/file?t=${q(token())}#page=${page}`,
  info: (bible: string, ref: string, pos: number, signal?: AbortSignal, word?: string) =>
    req<WordInfo>('GET', `/info?bible=${q(bible)}&ref=${q(ref)}&pos=${pos}${word ? `&word=${q(word)}` : ''}`, undefined, false, signal),
  interlinear: (book: number, chapter: number) =>
    cached(inter, `${book}/${chapter}`, () => req<Interlinear>('GET', `/interlinear?bible=BSB&book=${book}&chapter=${chapter}`)),

  // ---- Phase 4 ----
  planTemplates: () => req<PlanTemplate[]>('GET', '/plans/templates'),
  plans: () => req<PlanGroups>('GET', '/plans'),
  plan: (id: number) => req<Plan>('GET', `/plans/${id}`),
  createPlan: (body: { template: string; name?: string; start?: string | null; days?: number[]; bible?: string; range?: string; sessions?: number }) =>
    req<Plan>('POST', '/plans', body),
  putPlan: (id: number, body: { name?: string; bible?: string | null; archived?: boolean }) => req<Plan>('PUT', `/plans/${id}`, body),
  deletePlan: (id: number) => req<void>('DELETE', `/plans/${id}`),
  // serialized: the backend rewrites the plan's session list per PUT, so two in flight lose one update
  planDay: (id: number, day: number, done: boolean) => {
    const p = dayQueue.catch(() => {}).then(() => req<PlanSession>('PUT', `/plans/${id}/day/${day}`, { done }))
    dayQueue = p
    return p
  },
  skipToLatest: (id: number) => req<Plan>('POST', `/plans/${id}/skip-to-latest`),
  compare: (ref: string, bibles: string[], base: string | undefined, ignore: string[], signal?: AbortSignal) =>
    req<Comparison>('GET', `/compare?ref=${q(ref)}&bibles=${q(bibles.join(','))}${base ? `&base=${q(base)}` : ''}&ignore=${q(ignore.join(','))}`,
      undefined, false, signal),
  copy: (ref: string, bible: string, o: CopyOpts, signal?: AbortSignal) => {
    const p = new URLSearchParams({ ref, bible, ...Object.fromEntries(Object.entries(o).map(([k, v]) => [k, String(v)])) })
    return req<CopyResult>('GET', `/copy?${p}`, undefined, false, signal)
  },
  home: (bible: string) => req<HomeData>('GET', `/home?bible=${q(bible)}`),

  // ---- sync (phrases only travel in these bodies) ----
  syncStatus: () => req<SyncStatus>('GET', '/sync'),
  syncEnable: () => req<{ phrase: string }>('POST', '/sync/enable'),
  syncJoin: (phrase: string) => req<SyncStatus>('POST', '/sync/join', { phrase }),
  syncNow: () => req<SyncStatus>('POST', '/sync/now'),
  syncPhrase: () => req<{ phrase: string }>('GET', '/sync/phrase'),
  syncOff: () => req<void>('DELETE', '/sync'),
  // ---- Phase 5: assistant ----
  assistantStatus: () => req<AssistantStatus>('GET', '/assistant/status'),
  assistantLogin: () => req<{ started: boolean }>('POST', '/assistant/login'),
  setApiKey: (key: string) => req<{ stored: boolean }>('POST', '/assistant/apikey', { key }),
  deleteApiKey: () => req<void>('DELETE', '/assistant/apikey'),
  conversations: () => req<ConversationMeta[]>('GET', '/assistant/conversations'),
  conversation: (id: number) => req<ConversationMeta & { messages: { role: string; content: unknown }[] }>('GET', `/assistant/conversations/${id}`),
  deleteConversation: (id: number) => req<void>('DELETE', `/assistant/conversations/${id}`),
  /** POST /assistant/chat: the raw streaming response (text/event-stream); the caller reads the body. */
  chat: async (body: unknown, signal: AbortSignal) => {
    const r = await fetch('/api/assistant/chat', {
      method: 'POST', signal, body: JSON.stringify(body),
      headers: { 'X-Telos-Token': token(), 'Content-Type': 'application/json' },
    })
    if (!r.ok || !r.body) {
      const detail = await r.json().then((j) => j?.detail, () => '')
      throw new Error(typeof detail === 'string' && detail ? detail : `Assistant request failed (${r.status})`)
    }
    return r.body
  },
}
const inter = new Map<string, Promise<Interlinear>>()
export type NoteBody = { title: string; body: string; notebook?: number | null; anchors: { ref: Ref | string; bible?: string | null }[] }
