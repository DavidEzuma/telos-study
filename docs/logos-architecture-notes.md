# Logos desktop — architecture notes (design input for Telos)

**Source.** Static, read-only inspection of the installed, licensed Logos build (Guides v56.0.0.242, .NET 10) and the owner's own SQLite files (opened `mode=ro`). Pass 1 read metadata only. Pass 2 decompiled method bodies with ILSpy 9.1: in `Logos.dll` the link-set, panel, guide-panel, resource-panel and Factbook-panel types, plus `Libronix.Utility.ViewModels` (panel ordering), and the whole Guides, DataTypes(.Core/.Bible), Factbook and LibraryReports assemblies. The decompiled output lives outside the repo. Nothing was executed, nothing was decrypted, and the verse-map data files were not opened: their format was read from the loader code. Everything below is paraphrase, with no code copied.

**Labels.** **Code** = observed in method bodies. **Meta** = from metadata or data only. **Inf** = inferred.

---

## 1. Link sets (`LDLS4.PanelLinkingManager`) — Code

**Data structures**
- `PanelLinkSet` = (kind `None | Index | Active`, int index). A–F are Index 1–6, and `FromIndex(n)` allows more. `Active` is "Follow".
- Manager (one per app):
  - `linkSet → set<panel>` (Index sets only) and `panel → linkSet`;
  - `follower → current source` (Follow only);
  - a suppressed-panels set;
  - pending requests keyed by `(source, target)` → a debounced dispatcher call.
- **Wiring is peer to peer.** When a panel joins a set, each member subscribes to every other member's `LinkedSettingsChanged`, provided `CanNavigateToPanel(other)` holds. A set has no state of its own: there is no "current reference of set A".

**Propagation when a panel navigates**
1. **The publisher raises `LinkedSettingsChanged`.**
   - A resource panel raises it immediately on `Navigated` and on a `CurrentPosition` change (scrolling), and debounced by **250 ms** on a selection change.
   - A guide raises it immediately when its `Key` changes.
2. **Each subscribed follower calls `RequestNavigationToSource(follower, publisher)`.** Followers are reached in event-subscription (join) order, with no priority.
3. **Guards, in order:**
   - the follower is suppressed;
   - **the re-entrancy rule:** some pending request has a *different* source;
   - the follower cannot navigate to the source, or is closed.

   Any of these drops the request. The re-entrancy rule kills echoes: while A is driving B, B's own change event cannot start a B→A request.
4. **Coalescing.** An identical pending `(source, target)` request is re-armed. Otherwise a new one is scheduled **30 ms** later, under a token linked to both panels' work groups.
5. **Firing.** `follower.NavigateToPanel(source)` runs inside a "navigating to linked panel" scope, which suppresses history entries and the visual flash. The request is then removed.

**Payload.** The publisher pushes nothing but the event; the follower *pulls* `source.GetCurrentReferences()`. For a resource this is an ordered list of the references or headwords on the milestones at the top of the view:
- the navigator's current item is moved first;
- hidden datatypes are dropped, except `bk`;
- followers filter out generic datatypes.

How each follower uses it:
- **Resource follower.**
  - If the source is a resource panel, it syncs display to display directly (same resource → same position).
  - Otherwise it tries each reference or headword in order, then the same again across other volumes of the series.
- **Guide follower** takes:
  - the first `BibleReference` → a passage key;
  - the first `LemmaReference` → a word key;
  - a `bk` Concept → a topic key;
  - a preaching theme, LSTO or counseling key likewise.

  The key is accepted only if at least one template section `SupportsKey`. A word guide has a fallback: if the source shows headwords, it maps up to **2** word numbers at the top of the view to the best lemma through the reverse interlinear (async, on the thread pool). Word-guide linking is licence-gated.

**Follow (Active)**
- The source is the first panel in the **MRU-ordered** open-panel list (activating a panel promotes it to index 0) that is not the follower and that the follower can navigate to.
- It is recomputed on every active-panel change and on every open or close. When it changes, the follower unsubscribes from the old source, subscribes to the new one and pulls immediately.

**Joining an Index set** (the panel becomes ready, or its `LinkSet` changes):
- Subscriptions go both ways, then `RequestNavigationToBestSource` asks every other member.
- Because of the re-entrancy rule only the first (MRU) member's request survives, so a new panel adopts the most recently active member's location.

**Suppression.** `SuppressPanelLinking` wraps programmatic "make ready" navigation and is lifted **100 ms** after the scope ends.

**Persistence** is in `PanelViewSettings` (`k=v|…`):
- `LinkSetIndex=<n>` or `LinkSetKind=Active|None`;
- written only for `Snapshot` (layouts) when the value differs from the panel kind's default;
- for kinds whose default is Active, `Preferences` stores `LinkSetKind=None` if the user turned Follow off;
- bookmarks and history never carry link sets.

This explains why `layouts.db` showed none.

## 2. Guides engine (`Libronix.DigitalLibrary.Guides`)

### Model (Meta, confirmed by Code)
- `GuideKey`: kinds `BibleReference, Word, SermonTheme, Topic, LstoTopic, CounselingTheme`. A Word key holds a surface word and/or a lemma, plus glosses, language and an optional word number.
- `GuideSectionKind.Info`: `Name, Title, SortTitle, Description, Version (default 1), SupportsManyPerTemplate, SupportedKinds[], SupportedKindsForSingleSectionGuides[] (defaults to SupportedKinds), SupportsKeyFilter, AcceptsNotes (default true), DefaultSettingsCreator, SectionCreator, feature availability`.
- `SupportsKey(key)` = `key.Kind ∈ SupportedKinds` **and** (no filter, or the filter passes).
- Registration goes through one explicit list (`SectionsUtility.RegisterSections`), and the template defines the order.
- Persistence is `Guides/guides.db`: `UserTemplates(Name, Xml, Version)` and `Guides(GuideId, TemplateName, Key, KeyStartSortKey, KeyPastEndSortKey, Xml)`. Saved guides are found by sort-key range overlap.

### Lifecycle (Code)
- **Create.** When the template *or key* changes, the container discards every section and recreates it from the template settings. There is no cross-key cache.
  - A template entry whose kind does not support the key becomes an invisible placeholder, which keeps indices aligned for move and insert.
  - Expanded or collapsed state comes from a per-section preference, keyed by name.
- **Run.** Work starts only on the *first* expand (or on being added already expanded). `StartWork`:
  1. cancels any previous run;
  2. checks availability;
  3. schedules the async `OnStartAsync` on the panel's work group.

  Spinners come from nested "working" scopes (section plus container).
- **Async model.**
  - Each run is one async method that hops to the thread pool for catalog, index and resource queries and back to the UI thread to mutate observable results.
  - Cancellation tokens are checked between items.
  - Results are published in **batches of 15**, so a section fills progressively.
  - Closing the panel cancels its work group. A key change cancels any background key resolution still pending.
- **More.** `FindMore` sets a "continuing" flag and re-runs `OnStartAsync`, which appends instead of clearing. `CanContinue` drives the link.
  - **Paging idiom:** fetch `limit + 2`. If the overflow would be a single item, show it inline rather than offering More (`minNeededToDisplayMoreLink = 2`).
  - Some sections keep the remainder in memory, and More just reveals the next page.
- **Cache.** Caching is section-local only. Commentaries, for example, keeps the grouped result per view mode, so switching views is instant.
  - `Clear()` empties it on Refresh, on Regenerate (after a settings change), and on a change of the word guide's selected reference range.
- **Availability.** A per-kind feature source checks whether the library holds a resource of a given type or trait:
  - CrossReferences: type `text.monograph.cross-references.bible` or trait `contains-cross-reference-footnotes`;
  - ImportantWords2: `lbx.importantwords` + `lbx.reverse-interlinear`;
  - Definition: dictionary, lexicon or encyclopedia;
  - TextualSearches: trait `supports-lemma`.

  An unavailable section shows no content, or an upsell.

### Key filters (Code)
- **Passage sections** (Commentaries, CrossReferences, ImportantPassages, ParallelPassages, WordByWord, TextualVariants, Outlines, LiteraryTyping, FigurativeLanguage, VersionComparison, Biblical People/Places/Things, the theology and grammar xref sections, MyContent):
  - kinds `{BibleReference, SermonTheme}`;
  - filter: a Bible key, or a sermon theme that is a Bible-reference theme;
  - single-section guides: `BibleReference` only.
- **Word sections** (OriginalLanguageTranslation, UsageSummary, Root, ClauseParticipants, GrammaticalRelationships, PrepositionUsage, CaseFrame) need a lemma whose language is not Latin.
  - WordSense and Phrases also accept a surface word with no lemma.
  - SeptuagintTranslation: Greek lemmas only.
  - OriginalLanguageDefinition: any lemma.
  - Hebrew/GreekWords: an English surface word with no lemma.
  - TextualSearches: a surface word that is not punctuation, or a lemma.
- **Other kinds:**
  - Definition: `{Word, Topic}`.
  - Journals: `{BibleReference, CounselingTheme, SermonTheme, Topic}`, but not word keys.
- **Many per template:** Translation, UsageSummary, Root, GrammaticalRelationships, Hebrew/GreekWords, PassagesWithLemma, LemmasInPassage, Concordance, Collections.

### Template XML (Code)
- **Shape:** `guide-template{name, kind, title?, version?, base?(user only)} > sections > section{name, version, addedIn?} > data{…section-owned…}`.
- **Parsing:**
  - `kind` is parsed case-insensitively;
  - an unknown kind marks the template unsupported;
  - unknown section names are silently skipped;
  - a section `version` mismatch is a hard error.
- **Upgrade:** a user template remembers its `base` system template. While the system version is above the user's, the system sections whose `addedIn` equals the next version are appended, unless already present.
- **Section settings** are one class per kind. `IsEquivalentTo` is used for dedupe and diffing. Examples:
  - Commentaries: `selected-collection`, `page-size`, `selected-view-mode`;
  - ImportantPassages: `reason-kind`, `direction`, `display-kind`;
  - WordByWord: `settings{ShowAllWords=true, LemmaOccurrenceCountThreshold=30, ShowAllPartsOfSpeech=false, SelectedResource}` plus `selected-parts-of-speech/part-of-speech{name}` and per-verse word state;
  - GrammaticalRelationships: a per-language `resource-id`.

## 3. Key sections — what they query (Code)

### Passage Guide
- **Commentaries**
  - **Candidates:** library resources with commentary types or traits, minus user-removed ones, intersected with the chosen collection.
  - **Query:** key-link destinations for the reference, limited to the candidates; order = the user's resource prioritisation.
  - **View modes** (ungrouped items go to "Other"):
    - Priority: flat list;
    - Series: no-series last, then sort title, then author;
    - Author: from the biblio milestone;
    - Era: `era` trait, ordered by a canonical era list, newest first;
    - Denomination: `author-denomination-group:` trait, via the controlled vocabulary;
    - Type: study bible, bible notes, then the `commentary-purpose` trait.
  - **Paging:** page size 10 (1–99), batch 15, overflow 2. Each item keeps only the references that intersect the key, after versification conversion.
- **CrossReferences** (classic) has two parts:
  - up to 10 key-link hits in cross-reference resources;
  - a harvest of `crossref` footnotes across every Bible that has them, at the key:
    1. convert each to the default `bible` datatype;
    2. drop targets inside the key;
    3. count how many Bibles cite each target;
    4. sort by count descending, then canonical order;
    5. show the **top 5** inline, plus an "all" link.

  It also counts how many targets exist in the user's top Bible, for "open N in resource".
- **ImportantPassages** (`CrossReferences2Section`) uses the `lbx.biblecrossreferences` dataset: the reasons for the key, a direction (to or from the key) and an optional reason-kind filter.
  - **ByRank:** ordered by score, page 10 (requests 12).
  - **ByType:** grouped by reason kind, sorted by localised title.
- **ParallelPassages**
  - Uses resources with the trait `has-parallel-passages`, prioritised by key link. Each ships a `ParallelPassages.xml` baggage file: `section{pos, title*} > parallel > passage{lbx:xref="space-separated refs"}`.
  - Keeps the parallels where any passage intersects the key. Columns are the distinct books, sorted.
  - Stops after **3** resources until More.
- **ImportantWords2**
  - The dataset returns the important lemmas for the word numbers in the range (via the reverse interlinear), with glosses from the preferred analysis.
  - Shows **10**; More reveals the next 10 from memory.
  - Hit previews page with a "+1 tail" rule: if exactly one item would remain, include it.
- **WordByWord**
  - Lists every tagged word per verse.
  - Unless a word was added explicitly: with ShowAllWords off, it hides lemmas occurring more than **30** times, and it applies the part-of-speech filter (default V/N/Adj/Adv).
  - Verses page 10.
- **TextualVariants** groups resources by the traits `textual-variants:{textual-commentary, modern-edition, transcription, ancient-version}`. Manuscripts are behind an online feature.

### Bible Word Study
- **Definition**
  - Searches lexicons, dictionaries and encyclopedias with a key-link query on headword + language (a `bk` concept for topics), result limit **7**.
  - Shows the first hit's article excerpt (**1000 chars**) plus the next **5** links. More appears if 7 came back, and re-queries with no limit.
- **OriginalLanguageTranslation**
  1. For each preferred reverse interlinear, get the "joined translations" of the lemma, optionally clipped to the selected range.
  2. Stem each translation word with the language stemmer.
  3. Merge identical stem sequences, sum the references and sort by count descending.
  4. Draw a donut with the top **11** labelled.

  Each translation's concordance is capped at **100** references.
- **Hebrew/GreekWords** (English key) works the other way round: lemmas behind the English word, sorted by count, coloured by their most common shared root.
- **WordSense**
  1. Map the lemma to the word-sense dataset's analysis, then find its senses.
  2. Per sense, group occurrences by lemma (across languages), clipped to the range.
  3. Draw a sparkline over the canon: this lemma in colour, the sense's other lemmas in grey.
  4. Sort senses by occurrence count descending, then label; show **5**, with More when there are 6 or more.
- **UsageSummary**
  1. From the grammatical-relationships dataset, get the lemma hits grouped by grammatical context (subject of, object of, …).
  2. Per context, build KWIC lines from the reverse-interlinear alignment, in translation and in the original.
  3. Merge near-identical lines, counting "similar" hits.
  4. Keep the top **4** per context by that count.
- **GrammaticalRelationships** uses the same dataset grouped by constituent. Related words are sorted by hit count descending, and the groups follow a fixed role order.
- **PassagesWithLemma / LemmasInPassage** call an *online* service (resources plus heading), filtered by collection. **Concordance** is feature-flagged: page 5, previews 150/500 chars, canonical order.

## 4. References (`Libronix.DataTypes.*`) — Code

**String grammar**
- A reference is `<datatype>.<data>`. The manager splits at the first `.`. Bible datatypes are named `bible` or `bible+<map>`.
- **Point** = `book[.chapter[.verse][.part]]`:
  - **book** is the *canonical* book number, not the datatype's internal index.
  - **chapter** is one of: a number; `<n><LETTER>`; `<LETTER>`; or a special word `prologue | prologuefrom248 | prologue1 | prologue2 | title | inserted | subscript | subscript1 | subscript2`.
  - **verse** is a number with an optional lowercase addition letter (`12a`), or verse 0 with a special: `.prologue | .prologue1 | .prologue2 | .title | .titleA–C | .title1 | .title2 | .x | .subscript`.
  - **verse part** is `.a`, `.b`, ….
- **Range** = point `-` point. The first `-` splits, and the end point is written in full (`bible+kjv.20.8.12-20.8.14`).
- A trailing `+` means "and the next verse" (f.), and `++` means "and following" (ff.). Both are stored as a range with a middle point and are not allowed together with verse parts.

**Books**
- Canonical numbering runs 1–103:
  - 1–39: the OT;
  - 40–60: deuterocanon and apocrypha (42 AdditionsToEsther, 54 AdditionalPsalm, 58 Ode, 60 Laodiceans);
  - 61–87: the NT (Matthew–Revelation);
  - 88–103: extra books (Enoch, DSS psalms, 2 Baruch, 4 Ezra, Psalm 151A/B).
- Each datatype has its own book list: number, canonical number, single-chapter and single-verse flags, and chapters (type, value, letter, verse counts). Each book is bound to *a* verse map, so maps can mix per book. Two index maps (book number → index, canonical → index) do the lookups.

**Versification conversion**
- **Storage.** There are **217** named maps (KJV, ESV, LXX, BHS, NA27, VUL, NRSV, LEB2, …). They live in a zip, `VerseMapInfo.dat`, inside `DataTypeInfo.dll`:
  - `<MAP>.dat` — the book table;
  - `<MAP>.vmp` — for each target map name, a list of indices into a shared pool, plus book fallbacks;
  - `deltas` and `point-deltas` — the shared, deduplicated pools.
- **Point** = a 7-component vector (book, chapterType, chapter, chapterLetter, verse, verseAddition, versePart).
- **Table** (source → target): a sorted list of segments `[start, end]` in source coordinates. Each segment points at a run of offset vectors:
  - 0 offsets = no equivalent;
  - 1 = a uniform shift;
  - 2n = n target ranges, each given as a (start-offset, end-offset) pair.
- **Algorithm:**
  1. Binary-search the segment containing the range start, and the one containing the end.
  2. For each segment in between, clip it to the input and add the offsets componentwise to the clipped endpoints. One-to-many mappings emit several ranges.
  3. Map canonical books back to the target datatype's books, dropping any it lacks.
  4. Sort and merge.
  5. If the input was whole chapters or books, collapse the result back to chapter or book form.
- **Book fallbacks.** If the target lacks a canonical book, an allowed fallback book is tried. Built in: Ezra↔Nehemiah (15↔16) and Esther↔AdditionsToEsther (17↔42).
- **KeyLink** (Meta): `keylinkmanager.db` holds `KeyLinkRules(Rank, Resource, DataType|Language, Reference)`.

## 5. Factbook (`Faithlife.LibraryReports`, `Libronix.DigitalLibrary.Factbook`) — Code

**ReportId strings**
- `ref:<datatype ref>`, or `ref:["<lemma ref>","<word-number ref>"]` (a JSON array when extra values are present);
- `word:<lang>:<NFC word>`;
- `res:<resourceId>`;
- `disambiguationtext:<text>`;
- `disambiguationids:[…json…]`.

Legacy strings count as a resource id when they contain no `.`, or when their first `:` comes before the first `.`.

**Resolving a key to an entity**
- Results are memoised per ReportId in an unbounded concurrent dictionary, one per provider instance.
- `ref:`, in order:
  1. a lemma (array form) → the UAV ("Unified Annotation Vocabulary") entry for that lemma;
  2. otherwise a UAV entry looked up by id (`bk.#Jesus`, LCO, biographies, …);
  3. otherwise, if it parses as a Bible reference → a passage report;
  4. otherwise null.
- `res:` → a UAV lookup by resource id. `word:` → a word report.
- Entity cards (Person, Place, Thing, Concept, Event, PreachingTheme, lemma, LSTO, biography, cultural concept) are built from the matching dataset and cached per reference.
- **Navigation from a linked panel:** the first Bible or lemma reference wins. Failing that, it takes the first reference, or a day-of-year derived from a date, that the UAV maps to a primary id. The default report is `bk.#Jesus`.

**Lenses are applied client-side**
- `ReportContentPlan` is a fixed, ordered table of **40** `SectionKind`s, each with a lens list. The Factbook and Guidebook plans are currently identical.
- **Lens rules:**
  - `null` → the section appears in every lens;
  - `[]` → it appears only in All;
  - otherwise only in the listed lenses.
- **Lens order:** Biblical, Library, Theological, Counseling, Discover, with **All** (the full list) prepended. A disambiguation id gets a single Disambiguation section instead.
- **Filtering:** each section's generator reports which lenses it supports for the entity. By default this is all or nothing, via `SupportsInputAsync`.
  - A lens survives only with **≥2 "important" sections**. v1/v2 pairs count once, and Heading, FactbookTags, FromYourLibrary, Bookstore and SeeAlso are ignored.
  - The lens bar is shown only if more than one lens survives.
  - Some sections take lens-specific input: Books, Commentaries, Passages, KeyArticle2, Sermons2, Theologies, RelatedTopics, QuestionsToAsk, Journals2, Dictionaries2.

**Generation**
- A request lists sections, and the first is the *primary*.
- The local generator runs **≤4** jobs at once. It returns when the primary is done, plus whatever else finishes within **2 s** of the first completion.
- Unfinished jobs keep running, keyed by `report-key JSON + section-input JSON`, so the next request re-attaches to them: an in-flight dedupe cache. Navigation `Reset()` cancels them all.
- **Paging:** the first page is **5** items, later pages **50**. If the remaining count is ≤ limit + 1, everything is returned and there is no `next`. `next` is an opaque encoded DTO holding the skip offset.

**Client**
- The online HTTP API is preferred; the local generator is used offline or when "prefer local" is set.
- `GetReport` has a **5 s** timeout with fallback to local. `Generate` has no timeout.
- Local `SeeAlso` layout links are injected into the results.

## 6. Panel hosting, Home, New tab (Meta, unchanged)

- `PanelKind.Info`: name, titles, icons, `DefaultPosition`, `IsSingleInstance`, `ToolKind`, creators, `DefaultLinkSet`, URI aliases, `TryCreateSettingsForReference`, licence gate.
- Layout → registry by `Kind` → typed settings loaded from `k=v|…` (URL-escaped) → `CreatePanel` → `ApplySettingsCore`. `PanelViewSettingsPurpose` (`Bookmark, History, Preferences, Snapshot, Shortcut`) changes what is serialised.
- CEF hosts (Factbook, Home, NewTab) receive link-set state (`resourceLinkSetChanged`).
- Home cards: `{Kind, Rank, CardSize S/M/L, per-kind cap}`. New Tab sections: `{Title, Items[{AppCommand, Title, Subtitle, IconUri}], Next}`.

---

## Implications for Telos

**Link sets**
1. **Pull, don't push.** A panel only emits `changed`. The mediator asks each follower to pull `currentRefs()` from the source: an ordered list of ref, lemma or headword, best first. No set-level "current ref" is needed, and it removes a whole class of sync bugs.
2. **Copy the guards exactly.**
   - Per `(source, target)` coalescing: 30 ms.
   - A selection-change debounce: 250 ms. Navigation and scrolling fire immediately.
   - The re-entrancy rule: refuse new requests while a request from another source is pending.
   - A `navigatingFromLink` flag that suppresses history entries.
3. **Follow** = the first panel in an MRU list (focus moves a panel to the front) that the follower can consume. Keep the MRU array in the layout store. Joining a set pulls from the most recently active member.
4. **Persist** only `linkSet` per panel (`params.linkSet = 'A'..'F' | 'follow'`), and omit it when it equals the kind's default. Drop the "current ref per set" idea from SPEC.

**Guide engine (Phase 2)**

5. **Descriptor registry** `{name, version, keyKinds, filter(key), available(db), many, defaultSettings, run}`. Use the observed filters:
   - passage sections: `ref`;
   - word sections: a lemma that isn't Latin;
   - English-word sections: no lemma.

   Template JSON: `{name, keyKind, version, base?, sections:[{name, version, addedIn?, settings}]}`. Skip unknown sections, and on load append system sections whose `addedIn` is newer.
6. **Key change** means a fresh section list (no cross-key cache). Run a section only when it is expanded, and remember collapsed state per section name. Cancel with AbortController.
7. **One paging contract** for guide and factbook sections: `{items, next}`, with a server-side limit+1 or limit+2 probe so a lone trailing item is shown inline instead of a More link. Defaults: guides 10, Factbook 5 then 50, word senses 5, usage KWIC 4 per group.
8. **Starter-section algorithms with Telos data:**
   - CrossReferences: OpenBible votes standing in for the "number of Bibles citing" count. Exclude in-key targets, sort by votes then canonical order, show the top 5 inline and the rest behind More.
   - ParallelPassages: a JSON resource shaped like `section > parallel > passage[]`; keep the parallels intersecting the key.
   - WordByWord: TAHOT/TAGNT words per verse; hide lemmas with frequency > 30 unless "show all"; part-of-speech filter.
   - Translation: group KJV/ESV alignment glosses by stemmed text, count, sort descending, donut with the top 11.
   - Definition: the first lexicon entry truncated to 1000 chars, plus 5 more links.
   - Commentaries: group by series, author or era from resource metadata, in the user's priority order.
9. **Availability = data presence.** Each descriptor declares the tables or datasets it needs, and the UI hides or greys a section when they are missing.

**References**

10. **Store refs as `bible[+map].B.C.V[-B.C.V]`** using Logos canonical book numbers. OT and NT 1–66 map to 1–39 and 61–87, which leaves room for the deuterocanon later. Support `a`/`b` verse additions and `+`/`++`.
11. **Versification table:**

    `versemap(src, dst, src_start, src_end, dst_start_off, dst_end_off)` (offset tuples, several rows for one-to-many, none for "no equivalent").

    Look up the start and end segments by binary search, clip, add the offsets, then merge. Start with KJV↔LXX/MT Psalms titles and Malachi 4, plus the Ezra/Nehemiah fallback.

**Factbook (Phase 3)**

12. **Ids** are `ref:<ref>`, `ref:[lemma, wordNumber]` and `word:<lang>:<text>`. Resolve them via an entity table (Theographic) and fall back to a passage report.
13. **Ship the lens table in code:** sections × lenses with the null/[]/list semantics. Filter by `supports(entity)`, hide lenses with fewer than 2 important sections, and hide the lens bar when only one lens survives.
14. **Generate endpoint:** run ≤4 sections concurrently, return the primary plus whatever is done 2 s later, and keep the in-flight jobs keyed by `(id, section-input)` so the client's follow-up request re-attaches.

**Panel hosting / Home** (unchanged)

15. A `panelKinds` registry `{kind, title, icon, singleInstance, defaultLinkSet, createParams(ref?), component, paramsVersion}`. Home cards are `{kind, rank, size, removable}`. New Tab items carry the same command vocabulary as the Go box.

---

**Remaining unknowns**
- **Resource prioritisation.** The scoring inside `KeyLinkManager.EnumerateKeyLinkDestinations` and `PrioritizeResources` (in `Libronix.DigitalLibrary.dll`) was not read. Only "user priority, then rule rank" is inferred.
- **Cross-references and grammatical relationships.** `BibleCrossReferenceReasonKind` values and the score formula, and the grammatical-relationship role ordering (`GrammaticalRelationshipsUtility.OrderModels`), were not read.
- **Server-side behaviour.** The HTTP Factbook service and the online LemmaInPassage service are opaque. Local generation mirrors the Factbook service, but server-only sections may differ.
- **Verse-map contents.** The actual mappings (which verses shift) are not documented, because the data was not opened.
- **Guide range selector.** `RangeSelector` filter semantics for word guides were not read beyond "regenerate on change".
