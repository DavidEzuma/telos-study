// Library (bibles, commentaries, imported PDFs + import) and the PDF reader panel (`book`): page text with the
// Bible references the importer detected turned into links, plus the original PDF in an <iframe> on demand.
import type { IDockviewPanelProps } from 'dockview-react'
import { BookOpen, ChevronLeft, ChevronRight, FileText, FileUp, Library, MessageSquareQuote, Trash2 } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import type { PanelParams, PdfPage, Resource } from '../types'
import { HoldButton, ProgressButton, Segmented } from '../ui/controls'
import { Handoff, SkeletonLines } from '../ui/effects'
import { openBible, openBook } from '../workspace'
import { usePanelParams } from './hooks'
import { RefLink } from './sections'

export function LibraryPanel() {
  const [items, setItems] = useState<Resource[] | null>(null)
  const [path, setPath] = useState('')
  const [title, setTitle] = useState('')
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  const refresh = () => api.library().then(setItems).catch(() => setItems([]))
  useEffect(() => { refresh() }, [])

  // The backend imports by local path (pywebview gives JS no file paths, so a path field is the desktop route).
  const doImport = async () => {
    setMsg(null)
    const p = path.trim().replace(/^"(.*)"$/, '$1')
    try {
      const r = await api.importPdf(p, title.trim())
      setMsg({ ok: true, text: `Imported “${r.title}”: ${r.pages} pages, ${r.refs} Bible references found.` })
      setPath(''); setTitle('')
      refresh()
    } catch {
      setMsg({ ok: false, text: 'That file could not be imported — check the path points to a readable PDF.' })
      throw new Error('import failed')
    }
  }
  const group = (kind: Resource['kind']) => items?.filter((r) => r.kind === kind) ?? []
  const section = (label: string, list: Resource[], row: (r: Resource) => ReactNode) =>
    list.length > 0 && <section className="lib-group"><div className="menu-title">{label} <span className="muted">{list.length}</span></div>{list.map(row)}</section>

  return (
    <div className="panel">
      <div className="panel-body">
        <div className="guide lib">
          <div className="guide-hero"><span className="eyebrow">Library</span><h2 className="guide-title">Your resources</h2></div>
          <div className="card lib-import">
            <div className="row-gap"><FileUp size={16} strokeWidth={1.75} /><strong>Import a PDF</strong></div>
            <p className="muted small">Paste the full path of a PDF on this computer. Its text is indexed for search and its Bible references show up in the Passage Guide under “Your Library”.</p>
            <div className="lib-import-row">
              <input className="input" placeholder="C:\Users\you\Documents\book.pdf" value={path} spellCheck={false} aria-label="PDF path" onChange={(e) => setPath(e.target.value)} />
              <input className="input lib-title" placeholder="Title (optional)" value={title} aria-label="Title" onChange={(e) => setTitle(e.target.value)} />
              <ProgressButton disabled={!path.trim()} onClick={doImport}>Import</ProgressButton>
            </div>
            {msg && <p className={msg.ok ? 'small accent' : 'small danger'} role="status">{msg.text}</p>}
          </div>
          <Handoff loading={!items} skeleton={<SkeletonLines widths={[30, 80, 70, 30, 90]} />}>
            {section('Your PDFs', group('pdf'), (r) => (
              <div key={r.id} className="lib-row">
                <button className="list-row" onClick={() => openBook(Number(r.id), 1)}>
                  <FileText size={16} strokeWidth={1.75} />
                  <span className="stack"><span>{r.title}</span><span className="muted small">{r.pages} pages · {r.path}</span></span>
                </button>
                <HoldButton label={`Remove ${r.title} from the library`} onConfirm={() => api.deletePdf(Number(r.id)).then(refresh)}><Trash2 size={14} strokeWidth={1.75} /></HoldButton>
              </div>
            ))}
            {section('Bibles', group('bible'), (r) => (
              <button key={r.id} className="list-row" onClick={() => openBible(String(r.id))}>
                <BookOpen size={16} strokeWidth={1.75} /><span className="menu-key">{r.id}</span><span>{r.title}</span>
              </button>
            ))}
            {section('Commentaries', group('commentary'), (r) => (
              <div key={r.id} className="list-row static" title={r.license}>
                <MessageSquareQuote size={16} strokeWidth={1.75} /><span>{r.title}</span><span className="muted small push">in the Passage Guide</span>
              </div>
            ))}
            {items && !items.length && <div className="empty"><Library size={20} strokeWidth={1.5} /><p>The library is empty.</p></div>}
          </Handoff>
        </div>
      </div>
    </div>
  )
}

// a citation as the importer finds it (telos/pdfs.py CITE), anchored at the reported offset
const CITE = /^(?:(?:[123]|I{1,3})\s?)?[A-Z][a-z]{1,14}\.?\s+\d{1,3}[:.]\d{1,3}(?:\s*[-–]\s*\d{1,3}(?:[:.]\d{1,3})?)?/

export function BookPanel({ api: panel, params }: IDockviewPanelProps<PanelParams>) {
  const p = usePanelParams(panel, params)
  const page = p.page ?? 1
  const [data, setData] = useState<PdfPage | null>(null)
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)
  const [mode, setMode] = useState<'text' | 'original'>('text')
  const [draft, setDraft] = useState(String(page))
  useEffect(() => setDraft(String(page)), [page])
  useEffect(() => {
    if (!p.pdf) return
    let live = true
    setLoading(true)
    setFailed(false)
    api.pdfPage(p.pdf, page).then((d) => live && setData(d)).catch(() => live && setFailed(true)).finally(() => live && setLoading(false))
    return () => { live = false }
  }, [p.pdf, page])
  useEffect(() => panel.setTitle(data ? `${data.title} · p. ${data.page}` : 'Book'), [panel, data])
  const go = (n: number) => data && n >= 1 && n <= data.pages && panel.updateParameters({ ...p, page: n })

  const body: ReactNode[] = []
  if (data) {
    let at = 0
    for (const r of [...data.refs].sort((a, b) => a.pos - b.pos)) {
      if (r.pos < at) continue
      const m = CITE.exec(data.text.slice(r.pos))
      if (!m) continue
      body.push(data.text.slice(at, r.pos), <RefLink key={r.pos} item={{ ref: r.ref, display: m[0] }} panelId={panel.id} />)
      at = r.pos + m[0].length
    }
    body.push(data.text.slice(at))
  }
  return (
    <div className="panel">
      <header className="panel-header">
        <span className="panel-heading">{data?.title ?? 'Book'}</span>
        <span className="spacer" />
        <Segmented label="Show" value={mode} onChange={setMode} options={[{ value: 'text', label: 'Text' }, { value: 'original', label: 'Original' }]} />
        <button className="icon-btn" aria-label="Previous page" disabled={!data || page <= 1} onClick={() => go(page - 1)}><ChevronLeft size={16} strokeWidth={1.75} /></button>
        <input className="input page-input" value={draft} aria-label="Page" onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && go(Number(draft))} onBlur={() => setDraft(String(page))} />
        <span className="muted small">/ {data?.pages ?? '…'}</span>
        <button className="icon-btn" aria-label="Next page" disabled={!data || page >= data.pages} onClick={() => go(page + 1)}><ChevronRight size={16} strokeWidth={1.75} /></button>
      </header>
      {mode === 'original' && p.pdf ? (
        <iframe className="pdf-frame" title="Original PDF" src={api.pdfFile(p.pdf, page)} />
      ) : (
        <div className="panel-body">
          <div className="book-page">
            <Handoff loading={loading} skeleton={<SkeletonLines widths={[100, 96, 100, 92, 98, 70]} />}>
              {failed || !p.pdf ? <div className="empty"><p>This page could not be read.</p></div> : data && (
                <>
                  {data.refs.length > 0 && <p className="muted small">{data.refs.length} Bible reference{data.refs.length > 1 ? 's' : ''} on this page — hover to preview, click to open in your Bible.</p>}
                  <div className="book-text">{data.text.trim() ? body : <span className="muted">No text on this page (scanned image?). Try “Original”.</span>}</div>
                </>
              )}
            </Handoff>
          </div>
        </div>
      )}
    </div>
  )
}
