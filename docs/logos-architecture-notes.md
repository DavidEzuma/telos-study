# Logos desktop — architecture notes (design input for Telos)

**Source.** These notes come from static, read-only inspection of the installed, licensed Logos build (Guides assembly v56.0.0.242, .NET 10) and of the owner's own SQLite files (opened `mode=ro`). Nothing was executed and nothing was decrypted. The notes are paraphrased: type names, data shapes, enums and flows, with no code.

**Labels.** **Obs** means read from metadata or data. **Inf** means inferred from names.

**Tooling.** `Logos.dll` (35 MB) is larger than REA's metadata budget, so REA rejected it (ev_14e611…). Its type, field, method and constant tables were read instead with a small read-only metadata reader, which gave the same results as REA on `Guides.dll`. Evidence IDs are listed at the end.

---

## 1. Guides engine (`Libronix.DigitalLibrary.Guides`)

### Model (Obs)
- **GuideKey**
  - Kinds: `GuideKeyKind` = `BibleReference, Word, SermonTheme, Topic, LstoTopic, CounselingTheme`.
  - Members: `Reference`, byte `StartSortKey`/`PastEndSortKey`, `NormalizedKey`, `SaveToString`, `Render`, `IsEquivalentTo`.
  - Subclasses:
    - `BibleReferenceGuideKey`: a reference, plus an optional pericope title and source resource.
    - `WordGuideKey`: a surface word *or* lemma reference, glosses, language, and an optional word number and source resource.
    - Topic, SermonTheme, LstoTopic and CounselingTheme keys.
- **GuideSectionKind**
  - A descriptor object, not a subclass. It wraps an `Info` record:
    - identity: `Name` (the stable id), `Title`, `SortTitle`, `Description`, `Version`;
    - `SupportsManyPerTemplate`;
    - `SupportedKinds` and `SupportedKindsForSingleSectionGuides` (arrays of key kinds);
    - `SupportsKeyFilter` (a predicate);
    - `AcceptsNotes`;
    - the factories `DefaultSettingsCreator` and `SectionCreator`;
    - a feature/licence availability source.
  - API: `SupportsKey`, `IsAvailable`, `CreateSettings` and `CreateSection`.
- **GuideSectionSettings** holds the per-instance config, serialised as XML: `SectionName`, `AddedInVersion`, `IsEquivalentTo`, and `CreateSettingsForNoteSubset`.
- **GuideSection** (a view-model) carries:
  - identity: `Kind`, `Key`, `Parent` (the container);
  - UI state: `IsExpanded`, `SettingsOpen`, `HasContent`, `Subtitle`;
  - paging: `CanContinue`, `PageSize`, `FindMore`;
  - lifecycle: `StartWork`, `DoStartAsync`→`OnStartAsync`, `Cancel`, `Restart`, `Regenerate`, `Clear`;
  - export: copy and rich-text export, and "Save as passage list" via `GetReferenceGroupsAsync` → `ReferenceGroup{Headings[], References[]}`;
  - notes: `AttachedNotes`.
- **GuideTemplate**
  - An *ordered* list of section settings.
  - Also holds `Kind` (a key kind), `Name`, `Title`, `Version`, `BaseSystemTemplateName` and `Source` (`System | SystemSingle | User`).
  - Supports add, insert, move, remove and upgrade.
- **GuideLibrary**
  - Keeps a name→section-kind registry and the system and user templates.
  - Lookups:
    - `GetSectionsSupportingKey(key)`;
    - `GetSingleSectionGuideWithSectionAndKeyKind`, which wraps one section as a guide;
    - `GetIntersectingGuideLinks(key)`, which finds saved guides overlapping a range.
  - Raises `AvailableSectionsChanged` when licences change.
- **GuideManager**
  - Owns `Guides/guides.db`:
    - `UserTemplates(Name, Xml, Version, sync…)`;
    - `Guides(GuideId, TemplateName, Key, KeyStartSortKey, KeyPastEndSortKey, Xml, sync…)`.
  - Saved guides are range-indexed by sort key. Both tables are empty on this machine.

### Registration and ordering (Obs)
- Each section class builds its kind descriptor(s) in a static initialiser.
- `SectionsUtility.RegisterSections` registers them through **one explicit central list**, with no reflection scanning. `ShouldRegisterSection` filters by product family.
- One class can register several kinds. `CommentariesSection` registers `Commentaries`, `Apparatus` and `Visualizations`, each filtering by different resource types.
- **Order comes from templates**, which are embedded XML resources (`Templates/*.lbxguide`) shaped as:

  `guide-template{name, kind, version} > sections > section{name, version} > data{settings attributes | child config}`

  - **PassageGuide** (`biblereference`): MyContent, Commentaries, Journals, ParallelPassages, CrossReferences, ImportantPassages, ImportantWords2, Atlas, BiblicalPlaces, BiblicalPeople, BiblicalThings, PassageGuideBiblicalEvents, Outlines, LiteraryTyping, FigurativeLanguage, CulturalConcepts, AncientLiterature, BiblicalTheologies, SystematicTheologies, ConfessionalDocuments, SermonArchives, SermonOutlines, SoundFaith, Theme, QuickOutline, Topics, Illustrations, Music, FaithlifeMusic, MediaResources, LogosMedia, Interactives, VersionComparison.
  - **ExegeticalGuide**: MyContent, TextualVariants, WordByWord, GrammaticalConstructions, ImportantWords2, LemmasInPassage, ImportantPassages, AncientLiterature, Commentaries, Journals, Grammars, Visualizations.
    - WordByWord settings: show all words, lemma-frequency threshold 30, parts of speech V/N/Adj/Adv.
  - **BibleWordStudy** (`word`): Definition, OriginalLanguageDefinition, OriginalLanguageTranslation, HebrewWords, GreekWords, SeptuagintTranslation, Root, WordSense, UsageSummary, ClauseParticipants, PrepositionUsage, Phrases, PassagesWithLemma, TextualSearches, CaseFrame.
  - **TopicGuide** has 16 sections. **SermonStarter** also exists. Theology and Counseling templates are *empty*, because the Factbook now serves them (§4).
- A user customisation copies the system template, keeps `BaseSystemTemplateName`, and is stored as XML.

### Execution (Obs + Inf)
- Work is lazy and per-section.
  - Obs: `StartWork` is called from `set_IsExpanded`, from being added, and from restart or regenerate.
  - Inf: collapsed sections never query.
- Each section runs its own cancellable async task under the container's shared work group. Inf: results appear section by section.
- Paging: `CanContinue`/`FindMore` re-enter `OnStartAsync` to append results. `PageSize` is per section (Commentaries has default, min, max and batch constants).
- Caching is section-local. Commentaries, for example, caches grouped results per view mode and regroups them by series, author, era, denomination or purpose. No global cache was found.
- Sections reach the library index, key links, reverse interlinear, notes and HTTP through a service locator, `IGuideServices`.
- **Container** (`GuideViewModel`, in Logos.dll):
  - holds `Key`, `Template`, `CompatibleSections` and `SelectedReferenceRange`;
  - supports add, move and remove of sections, collapse-all and expand-all, and undo.
- **Container settings** (`GuideViewSettings`) persist `TemplateName`, `Key`, the selected and override reference ranges, and `NoteSubset`.
- **Rendering:** a WPF view-model per section, showing link lists, rich-text snippets and charts.

### Section kinds (82 subclasses, grouped by purpose)
- **Reference keys:** MyContent (user notes and documents), Commentaries, Journals, Apparatus, Visualizations, ParallelPassages, CrossReferences, ImportantPassages, ImportantWords2, TextualVariants, WordByWord (lemma, gloss, frequency), GrammaticalConstructions, LemmasInPassage, VersionComparison (translation-difference chart), Outlines, QuickOutline, LiteraryTyping, FigurativeLanguage, CulturalConcepts, AncientLiterature.
- **Entities:** Atlas and BiblicalPeople/Places/Things/Events.
- **Categorised cross-references:** BiblicalTheologies, SystematicTheologies, ConfessionalDocuments, Grammars.
- **Preaching and media:** Sermon*, SoundFaith, PreachingResources, Theme, Topics, Illustrations, Music, MediaResources, Interactives.
- **Word keys:**
  - Definition (lexicons);
  - OriginalLanguageDefinition/Translation, Hebrew/GreekWords and SeptuagintTranslation (reverse-interlinear gloss statistics);
  - Root, WordSense, UsageSummary, ClauseParticipants, PrepositionUsage, Phrases;
  - PassagesWithLemma (concordance), TextualSearches, CaseFrame.
- **Topic keys:** RelatedVerses, TopicWebLinks, PersonalLetters, Lsto*.

## 2. Link sets and panel sync (`Logos.dll`, namespace `LDLS4`)

- **`PanelLinkSet`**
  - A value type with a kind (`None, Index, Active`) and an index.
  - Instances: `None`, `LinkSetA` to `LinkSetF`, and `Active`. Active is "Follow" (the star icon), which tracks whatever panel is active.
- **`PanelLinkingManager`**
  - A single *typed mediator*, not a generic bus.
  - State: the `linkSet→panels` and `panel→linkSet` maps, suppressed panels, and pending navigation requests.
  - Operations: add or remove a panel, `RequestNavigationToSource` and `RequestNavigationToBestSource`.
  - It watches panels opening, closing and becoming active.
- **Panel contract** (`PanelViewModel`, base of all panels):
  - Capabilities:
    - `SupportsPanelLinking` and `SupportsActivePanelLinking`;
    - `SupportsCurrentReferences` → `GetCurrentReferences()`;
    - `SupportsReferenceTarget`.
  - Publishing: `LinkedSettingsChanged` (debounced through `RaiseLinkedSettingsChangedSoon`) and `CurrentReferencesChanged`.
  - Following:
    - `NavigateToReferenceCore`, `NavigateToHeadwordCore`;
    - `CanNavigateToPanelCore(source)` / `NavigateToPanelCore(source)`, where the follower pulls state from the source;
    - an `IsNavigatingToLinkedPanel` guard, and `SuppressPanelLinking`.
- **Flow (Inf):**
  1. A panel raises LinkedSettingsChanged.
  2. The manager visits the other members of its set.
  3. If `CanNavigateToPanel(source)` is true, it calls `NavigateToPanel(source)`.
  - A guide derives its key from the source (`TryGetKeyFromPanel`, `TryGetKeyFromCurrentReferences`) or from the current word number.
- **Defaults and settings:** `PanelKind.DefaultLinkSet` sets the default. `PanelViewSettings` stores `LinkSet`, `TextSize`, `DefaultPosition`, `IsReferenceTarget` and `IsSidebarVisible`.
- **Opening panels:**
  - `NavigationRequest`: panel kind, settings, resource, reference, headword plus language, source and preferred resource.
  - `NavigationTarget`: new panel or floating window, tile id, before/after panel id, `LinkToSourcePanel`, `DoNotActivate`.

## 3. Panel and tool hosting

- **Registry:** `AppModel.m_dictPanelKinds`, keyed by name and gated by `ShouldRegisterPanelKind`. 64 view-models each declare a static `PanelKind`.
- **`PanelKind.Info`:**
  - name, titles and icons;
  - `DefaultPosition`, `IsSingleInstance`;
  - `ToolKind` (`Reference, Content, Lookup, Library, Passage, Publishers, Utilities, Guides, Documents, Special, Social, Interactive`);
  - `PanelCreator` and `SettingsCreator`;
  - `DefaultLinkSet`;
  - URI name and aliases for deep links;
  - flags: `IsHidden`, excluded from new-tab, excluded from history;
  - `TryCreateSettingsForReference`, i.e. "can this tool open at a reference?";
  - a feature/licence gate.
- **From layout to panel:**
  1. Look up the layout's `Kind` in the registry.
  2. `CreateSettings()` makes a typed `PanelViewSettings` subclass, and `Load` fills it from `k=v|k=v`. Nested values are URL-escaped (`%7c`, `%3d`).
  3. `CreatePanel(settings)` creates the panel, then `ApplySettingsCore` runs.
  4. Going back, `GetSettingsCore` → `Save`.

  `PanelViewSettingsPurpose` (`Bookmark, History, Preferences, Snapshot, Shortcut`) lets the same object serialise differently per purpose.
- **History** reuses the format: `history.db.Bookmark` = `Kind|k=v…`. Kinds seen in the user data: Resource, NotesTool, Search, Factbook, Information, CopyBibleVerses, VisualMarkup, StudyAssistant. No panel in the user's `layouts.db` carries a link set; Inf: the default is omitted.
- **Hybrid (CEF) panels** (`HtmlComponentPanelViewModelBase`: `ComponentName`, `EntryPointUri`, `CreateInitializationData`) host Factbook, Home and NewTab.
  - The JS bundles ship as resources in `Faithlife.*Host.dll`.
  - Interop DTOs cover init data (theme, locale), proxied and remote function calls, focus and size.
  - Panel-menu actions are strings such as `closeTab` and `duplicateTab`.
  - Every bundle contains `resourceLinkSetChanged` and `mapPanelKind`: link-set state is pushed into the web views.

## 4. Factbook (`Faithlife.LibraryReports`, `Libronix.DigitalLibrary.Factbook`)

- **A report engine keyed by `ReportId`.**
  - Prefixes: `ref:`, `word:`, `res:`, `disambiguationids:`, `disambiguationtext:`.
  - Examples from user history: `ref:bk.#Jesus`, `ref:lemma.lbs.el.μεθίστημι`.
- **Entity reference classes:** BiblePassage, BiblicalPerson, Place, Thing, Event, Concept, Biography, CulturalConcept, Lemma, WordSense, NamedText, PreachingTheme, ThematicOutline, TheologyTopic, CounselingTheme, TimelineEvent, DayOfYear.
  - Each provides title, other titles, description and icon.
  - Knowledge-base kinds: `Person, Place, Thing, Concept, Event, UniversalTimelineEvent, PreachingTheme, ThematicOutline, List, Era`.
- **Kinds and lenses:** `ReportKind` = `Factbook, Guidebook, Experimental`. Lenses = `All, Biblical, Library, Theological, Counseling, Discover`.
- **Section selection:**
  1. A `ReportContentPlan` (Factbook or Guidebook variant) requests template sections for `{template, key, language, reportKind}`.
  2. The response is `{Sections, Lenses[{Kind, Title, Sections}]}`, so **each lens is an ordered subset of sections**.
  3. `ReportGenerator` maps `SectionKind` → `ReportSectionGenerator{Kind, SupportsInputAsync, SupportedLensesForInputsAsync, GenerateSectionAsync}`.

  The result: the entity type decides which sections can apply, and the lens decides which appear and in what order.
- **SectionKind** has 45 values, for example Heading, KeyArticle, SeeAlso, PeoplePlacesThings, Events, Passages, ReferredToAs, Senses, Dictionaries, Commentaries, Books, Sermons2, RelatedTopics and Media. Some take a per-lens input. Outputs page with "next" tokens.
- **`FactbookViewSettings`:** `ReportId`, `Lens`, `Title`, `GuideOverride`. `GuideKindsNowSupportedInFactbook` confirms that the Topic, Theology and Counseling guides were folded into the Factbook.

## 5. References and data types (`Libronix.DataTypes.*`)

- **`DataType`:**
  - name and aliases;
  - flags: generic, hidden, versified, parse, detect;
  - culture-specific parse and render;
  - sort keys;
  - `ConvertReferencesTo`, `CanConvertReferencesTo`, `GetConvertibleDataTypes`.

  `DataTypeManager` loads the definitions from a compressed blob in `Libronix.DataTypes.DataTypeInfo.dll` (not opened).
- **Reference string `<datatype>.<value>`.** In `bible+kjv.20.8.12`:
  - `bible` is the family;
  - `+kjv` is the versification (verse map);
  - `20` is the book;
  - `8` is the chapter;
  - `12` is the verse.

  Bare `bible.` uses the default map.
- **Book numbers** (`CanonicalBibleBookNumber`): Genesis 1 … Malachi 39, deuterocanon and apocrypha 40–60, Matthew 61, Revelation 87, extras up to 103. For example, `bible+kjv.72.1` is Colossians 1.
- **Special chapters and verses:** chapter types `Special, Number, NumberLetter, Letter`. Specials include Prologue, Title, InsertedChapter and Subscript, plus verse additions such as Title, TitleA–C and Subscript. There are also 39 `NamedBibleReferenceRange` values (Torah, Gospels, PaulineEpistles, …).
- **Versification:**
  - Maps: `BibleVerseMap` (name, books, converter), obtained with `BibleVerseMapUtility.GetVerseMap(name)`.
  - Conversion: `DataType.ConvertReferencesTo(target)`, with equivalence checked by `ConvertsToSameBookChapterVerse`.
  - Rendering can append "[equivalent verses]".
- **Other families:**
  - In the user data: `bible+esv/kjv/leb2/csb2`, `page`, `bk` (Bible knowledge base, e.g. `bk.#Jesus`), `ymd`, `dayofyear`, `litcalendar+rcl`.
  - In code: `lemma.<analysis>.<lang>.<text>`, morph, root, word sense, Strong's, TWOT, and about 150 grammar-driven citation types.
- **KeyLink** routes references to resources. `keylinkmanager.db` holds `KeyLinkRules(Rank, Resource, DataType|Language, Reference)` plus per-resource indexed data types with a rank.

## 6. Home page and New tab

- **Home** (a CEF component) gets cards from `IHomePageCardProvider{Kind, GetCards, RegisterHandlers}`.
  - Every card has `Kind` and `Rank`, and sits in the Quickstart, Explore or GetStarted section, or in a banner.
  - Providers include VerseOfTheDay, ReadingPlan, Lectionary, DailyDevotional, PrayerList, UpcomingSermon, QuickStartLayout, CustomLayout, FromYourLibrary and Course.
  - `CardSize` = `Small, Medium, Large`, with a per-kind cap (`CardLimits`).
  - Cards are removable. Order is a static ranked list combined with preferences.
- **New tab** has the tabs `Everything | Reference`, where Reference uses the active panel's reference.
  - Content: `ListSectionDto{Title, Items, Next}` and `ListItemDto{AppCommand, Title, Subtitle, IconUri}`.
  - Sources: frequent and recent history, guides and single-section guides, workflows, documents, top Bibles, key-link resources for the reference, and tools.
  - Every item executes an *app command*.

---

## Implications for Telos

**Phase 2 guide engine**
1. **Section descriptors in one explicit registry** (`telos/guides/registry.py`). Each descriptor is:

   `{name, title, version, key_kinds:{"reference","word"}, supports(key), available(db), default_settings, run(key, settings, page)->Result}`

   Hide sections whose data is missing, e.g. WordByWord without tagged text.
2. **The template defines the order.** Store templates as JSON `{name, key_kind, base, sections:[{name, version, settings}]}`. Ship built-in Passage Guide and Bible Word Study templates. A user edit copies the template, keeps `base`, and is saved in `user.sqlite.guide_templates`.
3. **GuideKey union.** Use `{kind:"reference", ref}` or `{kind:"word", lemma|strongs, lang, surface?}`. Add integer `sort_start/sort_end` so saved guides and notes can be found by range overlap.
4. **Lazy per-section requests.** `GET /api/guide/section?name&key&settings&page` runs one request per *expanded* section.
   - Render each section as it arrives.
   - Collapsing aborts the request (AbortController), and "More" sends `next`.
   - Cache per `(section, key, settings-hash)` in memory.
5. **Structured results.** Return `{items, groups?, next?, subtitle?}` with typed links (`ref`, `lemma`, `resource`) and `reference_groups`. React renders them, and Copy and "Save as passage list" fall out of the same structure.
6. **Starter set.**
   - Passage Guide: CrossReferences (OpenBible), ParallelPassages, WordByWord/ImportantWords (TAHOT/TAGNT counts), People and Places (Theographic), Commentaries (Matthew Henry), MyContent.
   - Word Study: Definition (TBESH/G), Translation (gloss distribution), PassagesWithLemma, UsageSummary (morph breakdown).

**Link sets**
7. Add a **`follow`** option next to A/B/C. It tracks the active panel, like Logos's `Active` kind.
8. Use a **typed mediator** rather than pub/sub. Panel capabilities:
   - `canFollow`;
   - `currentRefs()` to publish;
   - `followRef(ref)` and `followWord(word)`;
   - optional `followPanel(source)` to pull state.

   Debounce publishing (~150 ms) and add a `navigatingFromLink` guard. A guide maps its source to a key: a ref gives a reference key, and a selected token gives a word key from its lemma or Strong's number.
9. Save link-set membership in each panel's `params`, and the current ref per set in the layout (as SPEC says).

**Panel hosting**
10. Add a frontend `panelKinds` registry: `{kind, title, icon, singleInstance, defaultLinkSet, createParams(ref?), component, paramsVersion}`.
    - `createParams(ref)` lets the Go box and New Tab open any tool at a reference.
    - `paramsVersion` enables layout migrations.

**Factbook (Phase 3)**
11. Model it as `entity id + lens → ordered section generators`.
    - Ids are `kind:value` (`person:Jesus`, `lemma:G3179`, `ref:43.3.16`).
    - Each generator has `supports(entity)` and `lenses`.
    - Start with two lenses, Biblical (Theographic entities, key passages, mentions) and Library (search hits, lexicons).
    - Reuse the guide engine's lazy, paged section API, so one engine serves both.

**References**
12. Keep books 1–66, and add a `versification` field (default `kjv`) to bibles and to `Ref`. Store the mappings in a `versemap` table, so conversion (Psalm titles, Malachi 4) is data rather than code.

**Home / New tab (Phase 4)**
13. Cards are providers returning `{kind, rank, size:S|M|L, removable}`. New Tab sections are `{title, items[{action, title, subtitle, icon}], next}`. Make `action` the same command vocabulary as the Go box.

---

**Unknowns.**
- The link-propagation order and timing are inferred from names; Logos.dll method bodies were not read.
- Per-section `SupportedKinds` are IL constants and were not read. Key kinds are inferred from the templates.
- The Factbook template and lens contents are server-provided.
- The verse-map data was not opened.
- `Libronix.DigitalLibrary.Controls.dll` and `ViewModels.dll` were only searched for linking-related names, which found nothing relevant.

**REA evidence.**
- Guides members: ev_585d5a2a… (summary ev_6ab795e1…).
- Guides resources: ev_1404751d…, ev_cbb73d1a….
- Factbook: ev_76fb48d2….
- LibraryReports: ev_ce863a99….
- DataTypes.Bible: ev_d3158a72….
- DataTypes.Core: ev_a5cb2944….
- ComponentHostUtility: ev_71d91dc8….
- BibleStudyPanelComponents: ev_f472423b….
- NewTabHost: ev_c2bdba23….
- HomePageHost: ev_6f49eca9….
- Logos.dll rejected (budget): ev_14e61148….
