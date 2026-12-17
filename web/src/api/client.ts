import type {
  Bible, Book, Chapter, Layout, LayoutMeta, Lexicon, ParseResult, Settings, SnapshotMeta, Suggestion,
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

async function req<T>(method: string, path: string, body?: unknown, keepalive = false): Promise<T> {
  if (mock) return mock(method, path, body) as Promise<T>
  const r = await fetch('/api' + path, {
    method,
    keepalive,
    headers: { 'X-Telos-Token': token(), ...(body ? { 'Content-Type': 'application/json' } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!r.ok) throw new Error(`${method} ${path} → ${r.status}`)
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

export const api = {
  bibles: () => req<Bible[]>('GET', '/bibles'),
  books: () => req<Book[]>('GET', '/books'),
  parse: (text: string) => req<ParseResult>('GET', `/parse?q=${q(text)}`),
  suggest: (text: string) => req<Suggestion[]>('GET', `/suggest?q=${q(text)}`),
  chapter: (bible: string, book: number, chapter: number) =>
    cached(chapters, `${bible}/${book}/${chapter}`, () =>
      req<Chapter>('GET', `/chapter?bible=${q(bible)}&book=${book}&chapter=${chapter}`)),
  lexicon: (strongs: string) => cached(lexicon, strongs, () => req<Lexicon>('GET', `/lexicon/${q(strongs)}`)),
  layouts: () => req<LayoutMeta[]>('GET', '/layouts'),
  layout: (name: string) => req<Layout>('GET', `/layouts/${q(name)}`),
  putLayout: (l: Layout) => req<unknown>('PUT', `/layouts/${q(l.name)}`, l),
  deleteLayout: (name: string) => req<void>('DELETE', `/layouts/${q(name)}`),
  snapshot: (l: Layout, keepalive = false) => req<unknown>('POST', '/snapshots', l, keepalive),
  snapshots: () => req<SnapshotMeta[]>('GET', '/snapshots'),
  getSnapshot: (id: number | string) => req<Layout>('GET', `/snapshots/${q(String(id))}`),
  settings: () => req<Partial<Settings>>('GET', '/settings'),
  putSettings: (patch: Partial<Settings>) => req<unknown>('PUT', '/settings', patch),
}
