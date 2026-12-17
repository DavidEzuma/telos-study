// Shapes follow docs/SPEC.md "HTTP API" exactly.
export type Ref = { book: number; chapter: number; verse?: number; endChapter?: number; endVerse?: number }
export type LinkSet = 'A' | 'B' | 'C'
export type LinkSets = Record<LinkSet, Ref | null>
export type Bible = { id: string; name: string; language: string; hasTokens: boolean }
export type Book = { num: number; osis: string; name: string; abbr: string; chapters: number }
export type Token = { surface: string; lemma: string; strongs: string; morph: string; gloss: string }
export type Verse = { v: number; text: string; tokens?: Token[] }
export type ChapterRef = { book: number; chapter: number }
export type Chapter = {
  bible: string
  book: number
  chapter: number
  title: string
  verses: Verse[]
  prev: ChapterRef | null
  next: ChapterRef | null
}
export type Lexicon = { strongs: string; lemma: string; translit: string; gloss: string; definition: string }
export type ParseResult = { ok: true; ref: Ref; display: string } | { ok: false; error: string }
export type Suggestion = {
  kind: 'reference' | 'bible' | 'layout' | 'command'
  label: string
  detail: string
  // backend actions: goto {ref} · open {bible, ref?} · layout {name} · complete {text}
  action: { type?: string; ref?: Ref | null; bible?: string; name?: string; text?: string } | null
}
export type LayoutMeta = { name: string; builtin: boolean; pinned: boolean; updated: string | null }
// `pinned` is optional on PUT: the backend keeps the stored flag when it is omitted.
export type Layout = { name: string; workspace: unknown; linkSets: LinkSets; pinned?: boolean }
export type SnapshotMeta = { id: number | string; created: string }
export type Settings = {
  theme: 'system' | 'light' | 'dark'
  railWide: boolean
  reducedMotion: 'system' | 'on' | 'off'
  // free-form extras the frontend keeps in the same settings object
  lastRef?: Ref
  homeCards?: string[]
}

export type PanelKind = 'bible' | 'home' | 'newtab'
// dockview panel params; the panel kind is the dockview component name.
export type PanelParams = { linkSet: LinkSet | null; bible?: string; ref?: Ref; focus?: boolean }
