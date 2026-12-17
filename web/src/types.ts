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
  kind: 'reference' | 'bible' | 'layout' | 'command'
  label: string
  detail: string
  // backend actions: goto {ref} · open {bible, ref?} · layout {name} · complete {text}
  action: { type?: string; ref?: Ref | null; bible?: string; name?: string; text?: string } | null
}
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
  lastRef?: Ref
  homeCards?: string[]
  /** per guide ('passage' | 'word'): section order, removed sections, expanded state by section id */
  guides?: Record<string, GuidePrefs>
}
export type GuidePrefs = { order?: string[]; removed?: string[]; open?: Record<string, boolean> }

// Guide engine (docs/SPEC.md "Guide engine")
export type GuideKind = 'passage' | 'word'
export type GuideDesc = { guide: GuideKind; key: string; title: string; sections: { id: string; title: string; limit: number }[] }
// items differ per section; renderers narrow them
export type SectionData = { id: string; title: string; offset: number; limit: number; items: any[]; total: number; more: boolean; [extra: string]: any }
export type RefItem = { ref: Ref; display: string; votes?: number; text?: string }

export type PanelKind = 'bible' | 'home' | 'newtab' | 'passageGuide' | 'wordStudy'
// dockview panel params; the panel kind is the dockview component name.
// Every panel owns its location (ref / word); link sets only tell followers to pull it (src/linking.ts).
export type PanelParams = { linkSet: LinkMode; bible?: string; ref?: Ref; word?: WordKey; focus?: boolean }
