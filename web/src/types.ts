// Shapes follow docs/SPEC.md "HTTP API" exactly.
export type Ref = { book: number; chapter: number; verse?: number; endChapter?: number; endVerse?: number }
export type LinkSet = 'A' | 'B' | 'C'
/** A–C (Index sets), 'follow' (Logos "Active": the most recently active compatible panel) or null (none). */
export type LinkMode = LinkSet | 'follow' | null
export type LinkSets = Record<LinkSet, Ref | null>
/** A word a panel points at: Strong's number (G26, H2617A) plus what is known about it. */
export type WordKey = { strongs: string; lemma?: string; surface?: string }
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
  kind: 'reference' | 'bible' | 'layout' | 'command' | 'word'
  label: string
  detail: string
  // backend actions: goto {ref} · open {bible, ref?} · layout {name} · complete {text} · wordstudy {strongs}
  action: { type?: string; ref?: Ref | null; bible?: string; name?: string; text?: string; strongs?: string } | null
}
/** GET /api/lexicon/search: lemmas by English gloss, lemma, transliteration or Strong's, most frequent first. */
export type LexiconHit = { strongs: string; lemma: string; translit: string; gloss: string; count: number; testament: string }
export type LayoutMeta = { name: string; builtin: boolean; pinned: boolean; updated: string | null }
// `pinned` is optional on PUT: the backend keeps the stored flag when it is omitted.
// linkSets is legacy (Phase 1 kept one ref per set); it is still written for older readers and read for old layouts.
export type Layout = { name: string; workspace: unknown; linkSets?: LinkSets; pinned?: boolean }
export type SnapshotMeta = { id: number | string; created: string }
export type Settings = {
  theme: 'system' | 'light' | 'dark'
  railWide: boolean
  reducedMotion: 'system' | 'on' | 'off'
  // free-form extras the frontend keeps in the same settings object
  /** Bible id that new Bible panels, Home and Copy use first; unset = the first plain-text Bible */
  defaultBible?: string
  lastRef?: Ref
  homeCards?: string[]
  /** per guide ('passage' | 'word'): section order, removed sections, expanded state by section id */
  guides?: Record<string, GuidePrefs>
  /** highlight style ids, most recently used first (selection toolbar shows 6; H applies the first) */
  recentStyles?: number[]
  /** reverse interlinear rows shown under BSB words */
  interRows?: ('lemma' | 'strongs' | 'morph')[]
  /** Home dashboard: removed card ids and column count */
  homeHidden?: string[]
  homeCols?: '3' | '4' | '5' | 'auto'
  copyOpts?: CopyOpts
  visualCopy?: { template?: string; dark?: boolean; aspect?: string }
  assistantModel?: string
}
export type CopyOpts = {
  format: 'plain' | 'html' | 'markdown'; refPosition: 'before' | 'after'; numbers: boolean; quotes: boolean; abbr: boolean; layout: 'paragraph' | 'lines'
}
export type GuidePrefs = { order?: string[]; removed?: string[]; open?: Record<string, boolean> }

// Guide engine (docs/SPEC.md "Guide engine")
export type GuideKind = 'passage' | 'word'
export type GuideDesc = { guide: GuideKind; key: string; title: string; sections: { id: string; title: string; limit: number }[] }
// items differ per section; renderers narrow them
export type SectionData = { id: string; title: string; offset: number; limit: number; items: any[]; total: number; more: boolean; [extra: string]: any }
export type RefItem = { ref: Ref; display: string; votes?: number; text?: string }

export type PanelKind = 'bible' | 'home' | 'newtab' | 'passageGuide' | 'wordStudy'
  | 'factbook' | 'search' | 'notes' | 'library' | 'book' | 'info' | 'passageList'
  | 'plans' | 'compare' | 'copy' | 'assistant'
// dockview panel params; the panel kind is the dockview component name.
// Every panel owns its location (ref / word); link sets only tell followers to pull it (src/linking.ts).
export type PanelParams = {
  linkSet: LinkMode; bible?: string; ref?: Ref; word?: WordKey; focus?: boolean
  interlinear?: boolean // Bible (BSB): reverse interlinear line shown (Logos AreInterlinearsVisible)
  fb?: string // Factbook key
  search?: SearchState
  pdf?: number; page?: number // PDF reader
  list?: number // passage list id
  note?: number // Notes panel: note to open
  plan?: number | 'new' // Reading plans: plan to show, or the create wizard
  cmp?: { bibles: string[]; base?: string; ignore: string[] } // Text comparison
  copy?: { ref: string; bible?: string; image?: boolean; text?: string } // Copy verses / Visual Copy
  conv?: number; ask?: string // Assistant: conversation to open, question to prefill
}

// ---- Phase 4 + 5 (docs/SPEC.md "Reading plans…", "Assistant") ----
export type PlanSession = { day: number; date: string | null; refs: { ref: Ref; display: string }[]; done: boolean }
export type Plan = {
  id: number; name: string; template: string; start: string | null; end: string | null; days: number[]; bible: string | null
  total: number; done: number; percent: number; behind: number; due: PlanSession[]; next: PlanSession | null
  group: 'today' | 'anytime' | 'later' | 'archived'; archived: boolean; sessions?: PlanSession[]
}
export type PlanGroups = Record<Plan['group'], Plan[]>
export type PlanTemplate = { id: string; name: string; description: string; sessions: number | null }
export type DiffOp = { op: 'equal' | 'insert' | 'delete' | 'replace'; base: [number, number]; words: [number, number] }
export type CompareText = { text: string | null; words: string[]; ops: DiffOp[] | null; percent: number | null }
export type Comparison = {
  ref: Ref; display: string; base: string; bibles: string[]; ignore: string[]; average: Record<string, number | null>
  verses: { chapter: number; verse: number; display: string; texts: Record<string, CompareText> }[]
}
export type CopyResult = { format: string; bible: string; refs: string[]; text: string; plain?: string }
export type HomeData = {
  continueReading: { ref: Ref; display: string; bible: string | null; source: string } | null
  plans: Plan[]
  verseOfDay: { date: string; ref: Ref; display: string; bible: string; text: string }
  recentNotes: Note[]
  pinnedLayouts: LayoutMeta[]
  stats: { bibles: number; commentaries: number; pdfs: number; notes: number; highlights: number; plans: number }
}
/** GET /api/sync (and the result of join / now; `changed` = this device's data changed) */
export type SyncStatus = { on: boolean; lastSync: string | null; error: string | null; running: boolean; changed?: boolean }
export type AssistantStatus = {
  signedIn: boolean; method: 'ant' | 'apikey' | null
  account: { organization?: string; email?: string; workspace?: string; profile?: string } | null
  ant: { installed: boolean }; keyring: boolean; install: Record<string, string> | null; models: string[]; defaultModel: string
}
export type ConversationMeta = { id: number; title: string; model: string; created: string; updated: string }

// ---- Phase 3 (docs/SPEC.md "Factbook", "Search", "Notes, highlights, notebooks") ----
export type SearchKind = 'bible' | 'morph' | 'books'
export type SearchView = 'verses' | 'aligned' | 'grid' | 'charts'
export type SearchState = { kind: SearchKind; q: string; bibles?: string[]; range?: string; parallel?: string[]; view?: SearchView }
export type SearchHit = {
  bible?: string; ref?: Ref; display?: string; text?: string; spans: [number, number][]; parallel?: Record<string, string>
  // morph columns
  pos?: number; surface?: string; lemma?: string; strongs?: string; morph?: string; label?: string; gloss?: string; english?: string
  // books
  book?: number; title?: string; page?: number; snippet?: string
}
export type SearchResult = {
  kind: SearchKind; q: string; offset: number; limit: number; items: SearchHit[]; total: number; more: boolean
  facets: { byBook?: { book: number; name: string; count: number }[]; byBible?: { bible: string; count: number }[]; byResource?: { book: number; title: string; count: number }[] }
}
export type FactbookSuggestion = { key: string; kind: string; name: string; detail: string; verseCount?: number }
export type FactbookReport = { key: string; kind: string; name: string; lens: string; lenses: string[]; sections: SectionData[] }
export type EntityCard = { key: string; kind: 'person' | 'place' | 'event' | 'topic'; name: string; verseCount: number; relation?: string; date?: string; count?: number }

export type HighlightKind = 'background' | 'underline' | 'text'
export type HighlightStyle = { id: number; name: string; color: string; kind: HighlightKind; shortcut: string; palette: string }
export type Anchor = { bible: string | null; ref: Ref; display: string }
export type Highlight = Anchor & { id: number; style: number; notebook: number | null; startWord: number | null; endWord: number | null; color: string; kind: HighlightKind }
export type Note = { id: number; title: string; body: string; notebook: number | null; anchors: Anchor[]; created: string; updated: string }
export type Notebook = { id: number; name: string; palette: string | null; created: string; updated: string }
export type PassageListMeta = { id: number; name: string; count: number; updated: string }
export type PassageList = { id: number; name: string; items: { ref: Ref; display: string; note: string }[] }
export type Resource = { id: string | number; kind: 'bible' | 'commentary' | 'pdf'; title: string; pages?: number; path?: string; added?: string; language?: string; license?: string }
export type PdfPage = { book: number; title: string; page: number; pages: number; text: string; refs: { ref: Ref; pos: number }[]; file: string }
export type InfoToken = { pos: number; surface: string; lemma: string; strongs: string; morph: string; label: string; gloss: string }
export type WordInfo = { bible: string; ref: Ref; display: string; pos: number; token: InfoToken | null; english: string | null; bsbPos: number | null; lexicon: Lexicon | null; approx?: boolean }
export type InterWord = { pos: number; english: string; strongs: string; lemma: string; translit: string; gloss: string; token: InfoToken | null }
export type Interlinear = { bible: string; book: number; chapter: number; title: string; verses: { v: number; text: string; words: InterWord[] }[] }
