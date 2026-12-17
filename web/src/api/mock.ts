// In-browser stand-in for the Telos backend (`npm run dev:mock`). Same shapes as docs/SPEC.md.
// State (layouts, snapshots, settings) persists in localStorage so "restore last session" can be exercised.
import type { Book, Chapter, Layout, Ref, Suggestion, Token } from '../types'

const B = `Gen,Genesis,50;Exod,Exodus,40;Lev,Leviticus,27;Num,Numbers,36;Deut,Deuteronomy,34;Josh,Joshua,24;Judg,Judges,21;Ruth,Ruth,4;1Sam,1 Samuel,31;2Sam,2 Samuel,24;1Kgs,1 Kings,22;2Kgs,2 Kings,25;1Chr,1 Chronicles,29;2Chr,2 Chronicles,36;Ezra,Ezra,10;Neh,Nehemiah,13;Esth,Esther,10;Job,Job,42;Ps,Psalms,150;Prov,Proverbs,31;Eccl,Ecclesiastes,12;Song,Song of Solomon,8;Isa,Isaiah,66;Jer,Jeremiah,52;Lam,Lamentations,5;Ezek,Ezekiel,48;Dan,Daniel,12;Hos,Hosea,14;Joel,Joel,3;Amos,Amos,9;Obad,Obadiah,1;Jonah,Jonah,4;Mic,Micah,7;Nah,Nahum,3;Hab,Habakkuk,3;Zeph,Zephaniah,3;Hag,Haggai,2;Zech,Zechariah,14;Mal,Malachi,4;Matt,Matthew,28;Mark,Mark,16;Luke,Luke,24;John,John,21;Acts,Acts,28;Rom,Romans,16;1Cor,1 Corinthians,16;2Cor,2 Corinthians,13;Gal,Galatians,6;Eph,Ephesians,6;Phil,Philippians,4;Col,Colossians,4;1Thess,1 Thessalonians,5;2Thess,2 Thessalonians,3;1Tim,1 Timothy,6;2Tim,2 Timothy,4;Titus,Titus,3;Phlm,Philemon,1;Heb,Hebrews,13;Jas,James,5;1Pet,1 Peter,5;2Pet,2 Peter,3;1John,1 John,5;2John,2 John,1;3John,3 John,1;Jude,Jude,1;Rev,Revelation,22`
const books: Book[] = B.split(';').map((s, i) => {
  const [osis, name, ch] = s.split(',')
  return { num: i + 1, osis, name, abbr: osis, chapters: +ch }
})

const bibles = [
  { id: 'BSB', name: 'Berean Standard Bible', language: 'en', hasTokens: false },
  { id: 'KJV', name: 'King James Version', language: 'en', hasTokens: false },
  { id: 'WEB', name: 'World English Bible', language: 'en', hasTokens: false },
  { id: 'TAHOT', name: 'Translators Amalgamated Hebrew OT', language: 'he', hasTokens: true },
  { id: 'TAGNT', name: 'Translators Amalgamated Greek NT', language: 'grc', hasTokens: true },
]

const JOHN3 = [
  'Now there was a man of the Pharisees named Nicodemus, a leader of the Jews.',
  'He came to Jesus at night and said, “Rabbi, we know that You are a teacher who has come from God. For no one could perform the signs You are doing if God were not with him.”',
  'Jesus replied, “Truly, truly, I tell you, no one can see the kingdom of God unless he is born again.”',
  '“How can a man be born when he is old?” Nicodemus asked. “Can he enter his mother’s womb a second time to be born?”',
  'Jesus answered, “Truly, truly, I tell you, no one can enter the kingdom of God unless he is born of water and the Spirit.',
  'Flesh is born of flesh, but spirit is born of the Spirit.',
  'Do not be amazed that I said, ‘You must be born again.’',
  'The wind blows where it wishes. You hear its sound, but you do not know where it comes from or where it is going. So it is with everyone born of the Spirit.”',
  '“How can this be?” Nicodemus asked.',
  '“You are Israel’s teacher,” said Jesus, “and you do not understand these things?',
  'Truly, truly, I tell you, we speak of what we know, and we testify to what we have seen, and yet you people do not accept our testimony.',
  'If I have told you about earthly things and you do not believe, how will you believe if I tell you about heavenly things?',
  'No one has ascended into heaven except the One who descended from heaven—the Son of Man.',
  'Just as Moses lifted up the snake in the wilderness, so the Son of Man must be lifted up,',
  'that everyone who believes in Him may have eternal life.',
  'For God so loved the world that He gave His one and only Son, that everyone who believes in Him shall not perish but have eternal life.',
  'For God did not send His Son into the world to condemn the world, but to save the world through Him.',
  'Whoever believes in Him is not condemned, but whoever does not believe has already been condemned, because he has not believed in the name of God’s one and only Son.',
  'And this is the verdict: The Light has come into the world, but men loved the darkness rather than the Light, because their deeds were evil.',
  'Everyone who does evil hates the Light, and does not come into the Light for fear that his deeds will be exposed.',
  'But whoever practices the truth comes into the Light, so that it may be seen clearly that what he has done has been accomplished in God.”',
]
const FILLER = [
  'The LORD is my shepherd; I shall not want.',
  'He makes me lie down in green pastures; He leads me beside quiet waters.',
  'He restores my soul; He guides me in the paths of righteousness for the sake of His name.',
  'Even though I walk through the valley of the shadow of death, I will fear no evil, for You are with me; Your rod and Your staff, they comfort me.',
  'You prepare a table before me in the presence of my enemies. You anoint my head with oil; my cup overflows.',
  'Surely goodness and mercy will follow me all the days of my life, and I will dwell in the house of the LORD forever.',
]
const t = (surface: string, lemma: string, strongs: string, morph: string, gloss: string): Token =>
  ({ surface, lemma, strongs, morph, gloss })
const GREEK = [
  t('Οὕτως', 'οὕτω, οὕτως', 'G3779', 'ADV', 'thus'), t('γὰρ', 'γάρ', 'G1063', 'CONJ', 'for'),
  t('ἠγάπησεν', 'ἀγαπάω', 'G0025', 'V-AAI-3S', 'loved'), t('ὁ', 'ὁ', 'G3588', 'T-NSM', 'the'),
  t('θεὸς', 'θεός', 'G2316', 'N-NSM', 'God'), t('τὸν', 'ὁ', 'G3588', 'T-ASM', 'the'),
  t('κόσμον,', 'κόσμος', 'G2889', 'N-ASM', 'world'), t('ὥστε', 'ὥστε', 'G5620', 'CONJ', 'so that'),
  t('τὸν', 'ὁ', 'G3588', 'T-ASM', 'the'), t('υἱὸν', 'υἱός', 'G5207', 'N-ASM', 'Son'),
  t('τὸν', 'ὁ', 'G3588', 'T-ASM', 'the'), t('μονογενῆ', 'μονογενής', 'G3439', 'A-ASM', 'only begotten'),
  t('ἔδωκεν,', 'δίδωμι', 'G1325', 'V-AAI-3S', 'he gave'),
]
const HEBREW = [
  t('בְּרֵאשִׁ֖ית', 'רֵאשִׁית', 'H7225', 'HR/Ncfsa', 'in the beginning'), t('בָּרָ֣א', 'בָּרָא', 'H1254A', 'HVqp3ms', 'he created'),
  t('אֱלֹהִ֑ים', 'אֱלֹהִים', 'H0430', 'HNcmpa', 'God'), t('אֵ֥ת', 'אֵת', 'H0853', 'HTo', '[obj.]'),
  t('הַשָּׁמַ֖יִם', 'שָׁמַיִם', 'H8064', 'HTd/Ncmpa', 'the heavens'), t('וְאֵ֥ת', 'אֵת', 'H0853', 'HC/To', 'and [obj.]'),
  t('הָאָֽרֶץ׃', 'אֶרֶץ', 'H0776', 'HTd/Ncfsa', 'the earth'),
]

type Stored = { layouts: Record<string, Layout & { pinned?: boolean; updated: string }>; snaps: (Layout & { id: number; created: string })[]; settings: object }
const LS = 'telos-mock'
const db: Stored = JSON.parse(localStorage.getItem(LS) ?? 'null') ?? { layouts: {}, snaps: [], settings: {} }
const save = () => localStorage.setItem(LS, JSON.stringify(db))
const BUILTINS = ['Single Bible', 'Two Bibles side by side', 'Bible + Original', 'Study (Bible + guide area)', 'Three columns', 'Reading focus']

function parse(text: string): { ok: true; ref: Ref; display: string } | { ok: false; error: string } {
  const m = /^\s*((?:[1-3]\s*)?[a-z][a-z .]*?)\.?\s*(\d+)?(?:\s*[:.]\s*(\d+))?(?:\s*[-–]\s*\d+)?\s*$/i.exec(text)
  if (!m) return { ok: false, error: 'Not a reference' }
  const key = m[1].toLowerCase().replace(/[ .]/g, '')
  const norm = (s: string) => s.toLowerCase().replace(/ /g, '')
  const book = books.find((b) => norm(b.osis) === key || norm(b.name) === key)
    ?? (key.length >= 2 ? books.find((b) => norm(b.name).startsWith(key) || norm(b.osis).startsWith(key)) : undefined)
  if (!book) return { ok: false, error: 'Unknown book' }
  const chapter = m[2] ? +m[2] : 1
  if (chapter < 1 || chapter > book.chapters) return { ok: false, error: `${book.name} has ${book.chapters} chapters` }
  const ref: Ref = { book: book.num, chapter, ...(m[3] ? { verse: +m[3] } : {}) }
  return { ok: true, ref, display: `${book.name} ${chapter}${m[3] ? ':' + m[3] : ''}` }
}

function chapter(bible: string, book: number, ch: number): Chapter {
  const b = books[book - 1]
  const info = bibles.find((x) => x.id === bible)
  const isJ3 = book === 43 && ch === 3
  const n = isJ3 ? JOHN3.length : 12 + ((book * 7 + ch * 3) % 14)
  const has = !info?.hasTokens || (bible === 'TAHOT' ? book < 40 : book >= 40)
  const pool = bible === 'TAHOT' ? HEBREW : GREEK
  const verses = !has ? [] : Array.from({ length: n }, (_, i) => {
    if (info?.hasTokens) {
      const len = 5 + ((i * 3 + ch) % 7)
      const tokens = (isJ3 && i === 15) || (book === 1 && ch === 1 && i === 0) ? pool
        : Array.from({ length: len }, (_, k) => pool[(i * 5 + k * 3 + ch) % pool.length])
      return { v: i + 1, text: tokens.map((x) => x.surface).join(' '), tokens }
    }
    return { v: i + 1, text: isJ3 ? JOHN3[i] : FILLER[(i + ch + book) % FILLER.length] }
  })
  const prev = ch > 1 ? { book, chapter: ch - 1 } : book > 1 ? { book: book - 1, chapter: books[book - 2].chapters } : null
  const next = ch < b.chapters ? { book, chapter: ch + 1 } : book < 66 ? { book: book + 1, chapter: 1 } : null
  return { bible, book, chapter: ch, title: `${b.name} ${ch}`, verses, prev, next }
}

function suggest(text: string): Suggestion[] {
  const s = text.trim().toLowerCase()
  if (!s) return []
  const out: Suggestion[] = []
  const p = parse(text)
  // action shapes mirror telos/server.py: goto / open / complete / layout
  if (p.ok) out.push({ kind: 'reference', label: p.display, detail: 'Go to reference', action: { type: 'goto', ref: p.ref } })
  for (const b of books) {
    if (out.length < 5 && b.name.toLowerCase().startsWith(s) && !(p.ok && p.ref.book === b.num))
      out.push({ kind: 'reference', label: `${b.name} 1`, detail: b.name, action: { type: 'goto', ref: { book: b.num, chapter: 1 } } })
  }
  const open = /^open\s+(\S+)\s*(.*)$/i.exec(text.trim())
  for (const b of bibles) {
    if (open && b.id.toLowerCase().startsWith(open[1].toLowerCase())) {
      const r = open[2] ? parse(open[2]) : null
      out.push(r?.ok
        ? { kind: 'command', label: `open ${b.id} ${r.display}`, detail: `Open ${b.name} in a new panel`, action: { type: 'open', bible: b.id, ref: r.ref } }
        : { kind: 'command', label: `open ${b.id} …`, detail: `Open ${b.name}`, action: { type: 'complete', text: `open ${b.id} ` } })
    } else if (b.id.toLowerCase().includes(s) || b.name.toLowerCase().includes(s))
      out.push({ kind: 'bible', label: b.id, detail: b.name, action: { type: 'open', bible: b.id } })
  }
  for (const name of [...BUILTINS, ...Object.keys(db.layouts).filter((n) => !BUILTINS.includes(n))])
    if (name.toLowerCase().includes(s)) out.push({ kind: 'layout', label: name, detail: 'Layout', action: { type: 'layout', name } })
  return out.slice(0, 12)
}

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms))

export async function handle(method: string, path: string, body?: unknown): Promise<unknown> {
  const url = new URL(path, 'http://x')
  const seg = url.pathname.split('/').filter(Boolean).map(decodeURIComponent)
  const qp = url.searchParams
  // ?slow in the page URL makes skeleton states easy to see
  await wait(new URLSearchParams(location.search).has('slow') ? 900 : 60)
  switch (`${method} ${seg[0]}`) {
    case 'GET bibles': return bibles
    case 'GET books': return books
    case 'GET parse': return parse(qp.get('q') ?? '')
    case 'GET suggest': return suggest(qp.get('q') ?? '')
    case 'GET chapter': return chapter(qp.get('bible')!, +qp.get('book')!, +qp.get('chapter')!)
    case 'GET lexicon': {
      const tok = [...GREEK, ...HEBREW].find((x) => x.strongs === seg[1])
      return { strongs: seg[1], lemma: tok?.lemma ?? '', translit: tok ? 'translit.' : '', gloss: tok?.gloss ?? '', definition: tok ? `${tok.gloss} — brief lexicon entry (mock data).` : '' }
    }
    case 'GET layouts':
      if (seg[1]) {
        if (db.layouts[seg[1]]) return db.layouts[seg[1]]
        return { name: seg[1], workspace: null, linkSets: { A: null, B: null, C: null } }
      }
      return [
        ...BUILTINS.map((name) => ({ name, builtin: true, pinned: !!db.layouts[name]?.pinned, updated: null })),
        ...Object.values(db.layouts).filter((l) => !BUILTINS.includes(l.name))
          .map((l) => ({ name: l.name, builtin: false, pinned: !!l.pinned, updated: l.updated })),
      ].sort((a, b) => +b.pinned - +a.pinned)
    case 'PUT layouts': {
      const l = body as Layout
      db.layouts[seg[1]] = { ...l, name: seg[1], pinned: l.pinned ?? db.layouts[seg[1]]?.pinned, updated: new Date().toISOString() }
      return save()
    }
    case 'DELETE layouts':
      delete db.layouts[seg[1]]
      return save()
    case 'POST snapshots':
      db.snaps = [{ ...(body as Layout), id: Date.now(), created: new Date().toISOString() }, ...db.snaps].slice(0, 10)
      return save()
    case 'GET snapshots':
      if (seg[1]) return db.snaps.find((x) => String(x.id) === seg[1])
      return db.snaps.map(({ id, created }) => ({ id, created }))
    case 'GET settings': return db.settings
    case 'PUT settings':
      db.settings = { ...db.settings, ...(body as object) }
      return save()
    case 'GET sync': return { on: false, lastSync: null, error: null, running: false }
  }
  throw new Error(`mock: unhandled ${method} ${path}`)
}
