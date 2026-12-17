// Go box (Ctrl+K / Alt+D): references, `open <bible> <ref>`, layout names. Suggestions come from /api/suggest.
import { BookOpen, Command, CornerDownLeft, Languages, LayoutGrid, Library } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { Fragment, useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import { closeGo, openGo, useReducedMotion, useStore } from '../store'
import type { Suggestion } from '../types'
import { ExpandingSearch, Handoff, SkeletonLines } from '../ui/effects'
import { getDock, GUIDE_COMMAND, isToolCommand, loadLayout, runCommand, runSuggestion } from '../workspace'

const EXAMPLES = [
  'John 3:16', 'Rom 8', 'open KJV Gen 1', 'guide Ps 23', 'word G26', 'search grace', 'fb Paul', 'notes',
  'plans', 'compare Rom 1:24', 'copy Ps 23:1-3', 'ask Who was Melchizedek?',
]
const GROUPS = { reference: 'Passages', bible: 'Bibles', layout: 'Layouts', command: 'Commands', word: 'Word Study' }
const ICONS = { reference: BookOpen, bible: Library, layout: LayoutGrid, command: Command, word: Languages }

// "Remembers last choice per query": the remembered suggestion is pre-selected next time.
const MEMORY = 'telos-go-memory'
const memory = (): Record<string, string> => JSON.parse(localStorage.getItem(MEMORY) ?? '{}')
const remember = (query: string, label: string) =>
  localStorage.setItem(MEMORY, JSON.stringify({ ...memory(), [query.trim().toLowerCase()]: label }))

export function GoBox() {
  const { open, panelId } = useStore((s) => s.go)
  const layouts = useStore((s) => s.layouts)
  const rm = useReducedMotion()
  const [q, setQ] = useState('')
  const [items, setItems] = useState<Suggestion[]>([])
  const [loading, setLoading] = useState(false)
  const [index, setIndex] = useState(0)
  const [miss, setMiss] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const scope = panelId ? getDock()?.getPanel(panelId)?.api.title : undefined

  useEffect(() => {
    if (!open) return
    setQ(''); setItems([]); setMiss(false)
    const down = (e: PointerEvent) => !box.current?.contains(e.target as Node) && closeGo()
    document.addEventListener('pointerdown', down, true)
    return () => document.removeEventListener('pointerdown', down, true)
  }, [open])

  useEffect(() => {
    const text = q.trim()
    setMiss(false)
    if (!text) { setItems([]); setLoading(false); return }
    let live = true
    setLoading(true)
    const t = setTimeout(() => {
      api.suggest(text)
        .then((list) => {
          if (!live) return
          setItems(list)
          setIndex(Math.max(0, list.findIndex((s) => s.label === memory()[text.toLowerCase()])))
        })
        .catch(() => live && setItems([]))
        .finally(() => live && setLoading(false))
    }, 90)
    return () => { live = false; clearTimeout(t) }
  }, [q])

  const done = (ok: boolean, label?: string) => {
    if (!ok) return setMiss(true)
    if (label) remember(q, label)
    closeGo()
  }
  const input = useRef<HTMLInputElement>(null)
  const choose = async (s: Suggestion) => {
    const r = await runSuggestion(s, panelId).catch(() => false)
    if (typeof r !== 'string') return done(r, s.label)
    setQ(r) // a completion such as "open KJV " — keep typing
    input.current?.focus()
  }
  const submit = async () => {
    // guide commands are ours, not the suggester's (it would read `word G26` as Genesis 26)
    if (GUIDE_COMMAND.test(q.trim()) || isToolCommand(q)) return done(await runCommand(q, panelId).catch(() => false))
    const s = !loading && items[index]
    if (s) return choose(s)
    done(await runCommand(q, panelId).catch(() => false))
  }
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') closeGo()
    else if (e.key === 'Enter') submit()
    else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      if (items.length) setIndex((i) => (i + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length)
    }
  }
  const example = async (text: string) => done(await runCommand(text, panelId).catch(() => false))

  return (
    <div className="go" ref={box}>
      <ExpandingSearch open={open} onOpen={() => openGo()} width={560} label="Go to a passage, Bible or layout (Ctrl+K)">
        <input
          ref={input}
          autoFocus
          className="go-input"
          value={q}
          placeholder={scope ? `Go to a passage in ${scope}` : 'Go to a passage, open a Bible or guide, load a layout…'}
          aria-label="Go"
          role="combobox"
          aria-expanded={open}
          aria-controls="go-list"
          aria-activedescendant={items.length ? `go-item-${index}` : undefined}
          spellCheck={false}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={onKey}
        />
        <kbd>Esc</kbd>
      </ExpandingSearch>
      <AnimatePresence>
        {open && (
          <motion.div className="go-drop" initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, transition: { duration: rm ? 0 : 0.08 } }} transition={{ duration: rm ? 0 : 0.16, delay: rm ? 0 : 0.05 }}>
            {!q.trim() ? (
              <div className="go-empty">
                <div className="menu-title">Try</div>
                <div className="chips">
                  {EXAMPLES.map((x) => <button key={x} className="chip action" onClick={() => example(x)}>{x}</button>)}
                  {layouts.slice(0, 3).map((l) => (
                    <button key={l.name} className="chip action" onClick={() => loadLayout(l.name).then(closeGo)}>
                      <LayoutGrid size={12} strokeWidth={1.75} />{l.name}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <Handoff loading={loading} skeleton={<SkeletonLines widths={[62, 48, 70]} />}>
                <div className="go-list" id="go-list" role="listbox">
                  {items.map((s, i) => {
                    const Icon = ICONS[s.kind] ?? Command
                    return (
                      <Fragment key={`${s.kind}/${s.label}/${i}`}>
                        {s.kind !== items[i - 1]?.kind && <div className="menu-title">{GROUPS[s.kind] ?? 'Other'}</div>}
                        <button id={`go-item-${i}`} role="option" aria-selected={i === index} className="go-item"
                          onPointerMove={() => i !== index && setIndex(i)} onClick={() => choose(s)}>
                          <Icon size={16} strokeWidth={1.75} />
                          <span>{s.label}</span>
                          <span className="muted push">{s.detail}</span>
                          <CornerDownLeft className="enter" size={14} strokeWidth={1.75} />
                        </button>
                      </Fragment>
                    )
                  })}
                  {!items.length && !loading && (
                    <p className="muted pad">{miss ? 'That is not a passage, Bible, guide or layout Telos knows.' : 'No suggestions — press Enter to try it as typed.'}</p>
                  )}
                  {miss && items.length > 0 && <p className="muted pad">That could not be opened.</p>}
                </div>
              </Handoff>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
