// Claude study assistant (docs/SPEC.md "Assistant"): sign-in / API key, model picker, conversation list, and a chat
// that renders the backend's SSE stream (thinking summary, tool chips, text with [[ref:]] / [[res:]] links).
import type { IDockviewPanelProps } from 'dockview-react'
import {
  ArrowUp, Check, ChevronDown, CircleX, KeyRound, LogIn, MessageSquarePlus, PanelLeft, Sparkles, SquareStop, Trash2,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import { fmtRef, setSettings, useStore } from '../store'
import type { AssistantStatus, ConversationMeta, PanelParams, Ref } from '../types'
import { HoldButton, ProgressButton, Toggle } from '../ui/controls'
import { Handoff, SkeletonLines } from '../ui/effects'
import { Popover } from '../ui/Popover'
import { getDock, navigateFrom, openBible, openBook, openFactbook, openTool } from '../workspace'
import { usePanelParams } from './hooks'
import { usePassageText } from './sections'

const MODELS: Record<string, [string, string]> = {
  'claude-opus-5-5': ['Opus 5.5', 'Default · careful, thorough study'],
  'claude-sonnet-5-5': ['Sonnet 5.5', 'Faster, lighter answers'],
  'claude-haiku-5-5': ['Haiku 5.5', 'Quickest and least costly'],
  'claude-fable-5-2': ['Fable 5.2', 'Most capable · slower, highest cost'],
}
const TOOL_LABEL: Record<string, (i: Record<string, string>) => string> = {
  get_passage: (i) => `Reading ${i.ref ?? 'the passage'}`,
  search_bible: (i) => `Searching the Bible${i.query ? ` for “${i.query}”` : ''}`,
  passage_guide_section: (i) => `Consulting the Passage Guide${i.ref ? ` on ${i.ref}` : ''}`,
  word_study: (i) => `Studying ${i.strongs_or_lemma ?? 'a word'}`,
  factbook_lookup: (i) => `Looking up ${i.query ?? ''} in the Factbook`,
  search_library: (i) => `Searching your library${i.query ? ` for “${i.query}”` : ''}`,
  list_notes: (i) => `Reading your notes${i.ref ? ` on ${i.ref}` : ''}`,
}
// dev-only: a simulated stream so the chat UI can be exercised without a (billed) Claude call
const MOCK_ALLOWED = import.meta.env.DEV  // build-time constant: never true in production, whatever localStorage says

type Tool = { id: string; name: string; input: Record<string, string>; state: 'run' | 'ok' | 'error' }
type Msg = { role: 'user'; text: string } | {
  role: 'assistant'; text: string; thinking: string; tools: Tool[]; streaming: boolean; stopped?: boolean
  error?: { kind: string; message: string }; refusal?: { category?: string; explanation?: string }; fallback?: { from: string; to: string }
}
type Asst = Extract<Msg, { role: 'assistant' }>
type Ev = { ev: string; data: any }

export function AssistantPanel({ api: panel, params }: IDockviewPanelProps<PanelParams>) {
  const p = usePanelParams(panel, params)
  const [status, setStatus] = useState<AssistantStatus | null>(null)
  const [statusFailed, setStatusFailed] = useState(false)
  const refresh = () => api.assistantStatus().then((s) => { setStatus(s); setStatusFailed(false); return s }, () => { setStatusFailed(true); return null })
  useEffect(() => { refresh() }, [])
  const [mock, setMock] = useState(() => MOCK_ALLOWED && localStorage.getItem('telos-mock-chat') === '1')
  const toggleMock = (on: boolean) => { setMock(on); localStorage.setItem('telos-mock-chat', on ? '1' : '0') }

  return (
    <div className="panel assistant">
      {statusFailed ? (
        <div className="empty"><p>The assistant service did not answer.</p><button className="btn" onClick={refresh}>Try again</button></div>
      ) : !status ? (
        <div className="pad"><SkeletonLines widths={[40, 80, 70]} /></div>
      ) : status.signedIn || mock ? (
        <Chat panelId={panel.id} p={p} status={status} refresh={refresh} mock={mock} setMock={toggleMock}
          setParams={(patch) => panel.updateParameters({ ...p, ...patch })} />
      ) : (
        <SignIn status={status} refresh={refresh} mockToggle={MOCK_ALLOWED ? <MockToggle on={mock} set={toggleMock} /> : null} />
      )}
    </div>
  )
}

const MockToggle = ({ on, set }: { on: boolean; set: (v: boolean) => void }) => (
  <label className="mock-toggle small muted" title="Developer: answer with a simulated stream instead of calling Claude">
    Simulated stream <Toggle label="Simulated stream" checked={on} onChange={set} />
  </label>
)

// ---- sign-in -----------------------------------------------------------------------------------------------

function SignIn({ status, refresh, mockToggle }: { status: AssistantStatus; refresh: () => Promise<AssistantStatus | null>; mockToggle: React.ReactNode }) {
  const [started, setStarted] = useState(false)
  const [loginError, setLoginError] = useState('')
  const [keyOpen, setKeyOpen] = useState(false)
  const [key, setKey] = useState('')
  const [keyError, setKeyError] = useState('')
  // after "Sign in", re-check every 3 s for two minutes while the user finishes in the browser
  useEffect(() => {
    if (!started) return
    const t = setInterval(refresh, 3000)
    const stop = setTimeout(() => clearInterval(t), 120000)
    return () => { clearInterval(t); clearTimeout(stop) }
  }, [started])
  const login = () => api.assistantLogin().then(() => setStarted(true), (e) => setLoginError((e as Error).message))
  const saveKey = async () => {
    setKeyError('')
    try {
      await api.setApiKey(key.trim())
      setKey('') // never kept or shown again
    } catch (e) {
      setKeyError((e as Error).message)
      throw e
    }
    setTimeout(refresh, 700)
  }
  const install = status.install
  return (
    <div className="panel-body">
      <div className="signin">
        <span className="signin-mark"><Sparkles size={22} strokeWidth={1.5} /></span>
        <h2>Study with Claude</h2>
        <p className="muted">Ask about passages, words, people and themes. Claude reads your library (Bible text, guides, the Factbook, your PDFs and notes) and links every passage it cites.</p>
        <button className="btn primary big" disabled={!status.ant.installed} onClick={login}><LogIn size={16} strokeWidth={1.75} />Sign in with Anthropic</button>
        <p className="muted small">Opens your browser to sign in to the Claude Console. Usage is billed to your Console organization (not a claude.ai plan).</p>
        {started && (
          <p className="signin-wait">Finish signing in in your browser; this page notices by itself. <button className="link-btn" onClick={refresh}>Check now</button></p>
        )}
        {loginError && <p className="danger small">{loginError}</p>}
        {install && (
          <div className="install card">
            <strong>Sign-in needs Anthropic’s <code>ant</code> command-line tool</strong>
            <dl>
              {Object.entries(install).map(([os, how]) => (
                <div key={os}><dt>{({ windows: 'Windows', macos: 'macOS', linux: 'Linux', go: 'With Go' } as Record<string, string>)[os] ?? os}</dt><dd>{how}</dd></div>
              ))}
            </dl>
            <span className="muted small">Then restart Telos, or use an API key below.</span>
          </div>
        )}
        <button className="link-btn" aria-expanded={keyOpen} onClick={() => setKeyOpen(!keyOpen)}><KeyRound size={14} strokeWidth={1.75} />Use an API key instead</button>
        {keyOpen && (
          <div className="key-form">
            <input className="input" type="password" autoComplete="off" spellCheck={false} placeholder="sk-ant-…" aria-label="Anthropic API key"
              value={key} onChange={(e) => setKey(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && key.trim() && saveKey().catch(() => {})} />
            <ProgressButton disabled={!key.trim()} onClick={saveKey}>Save key</ProgressButton>
            <p className="muted small">Kept in your system keyring (Windows Credential Manager). Telos never shows it again.</p>
            {keyError && <p className="danger small">{keyError}</p>}
          </div>
        )}
        {mockToggle}
      </div>
    </div>
  )
}

// ---- chat --------------------------------------------------------------------------------------------------

function Chat({ panelId, p, status, refresh, mock, setMock, setParams }: {
  panelId: string; p: PanelParams; status: AssistantStatus; refresh: () => Promise<AssistantStatus | null>
  mock: boolean; setMock: (v: boolean) => void; setParams: (patch: Partial<PanelParams>) => void
}) {
  const books = useStore((s) => s.books)
  const model = useStore((s) => s.settings.assistantModel) ?? status.defaultModel
  const [convs, setConvs] = useState<ConversationMeta[]>([])
  const [side, setSide] = useState(false)
  const loadConvs = () => api.conversations().then(setConvs).catch(() => {})
  useEffect(() => { loadConvs() }, [])

  const [msgs, setMsgs] = useState<Msg[]>([])
  const [convId, setConvId] = useState<number | null>(p.conv ?? null)
  const [loadingConv, setLoadingConv] = useState(false)
  const loadConv = (id: number) => {
    setLoadingConv(true)
    api.conversation(id).then((c) => { setConvId(c.id); setMsgs(fromHistory(c.messages)) }, () => setParams({ conv: undefined }))
      .finally(() => setLoadingConv(false))
  }
  useEffect(() => { if (p.conv != null && !(p.conv === convId && msgs.length)) loadConv(p.conv) }, [p.conv])

  const [input, setInput] = useState('')
  const box = useRef<HTMLTextAreaElement>(null)
  useEffect(() => {
    if (!p.ask) return
    setInput(p.ask)
    box.current?.focus()
    setParams({ ask: undefined })
  }, [p.ask])

  const [share, setShare] = useState(true)
  const ctxRef = p.ref ? fmtRef(p.ref, books) : ''
  const ctxWord = p.word ? `${p.word.strongs}${p.word.lemma ? ` ${p.word.lemma}` : ''}` : ''

  const abort = useRef<AbortController | null>(null)
  const busy = msgs.some((m) => m.role === 'assistant' && m.streaming)
  const patchLast = (fn: (m: Asst) => Partial<Asst>) =>
    setMsgs((all) => all.map((m, i) => (i === all.length - 1 && m.role === 'assistant' ? { ...m, ...fn(m) } : m)))

  const handle = ({ ev, data }: Ev) => {
    if (ev === 'thinking') patchLast((m) => ({ thinking: m.thinking + (data?.text ?? '') }))
    else if (ev === 'text') patchLast((m) => ({ text: m.text + (data?.text ?? '') }))
    else if (ev === 'tool_use') patchLast((m) => ({ tools: [...m.tools, { id: data.id, name: data.name, input: data.input ?? {}, state: 'run' }] }))
    else if (ev === 'tool_result') patchLast((m) => ({ tools: m.tools.map((t) => (t.id === data.id ? { ...t, state: data.isError ? 'error' : 'ok' } : t)) }))
    else if (ev === 'fallback') patchLast(() => ({ fallback: data }))
    else if (ev === 'refusal') patchLast(() => ({ refusal: data ?? {} }))
    else if (ev === 'error') patchLast(() => ({ error: data }))
    else if (ev === 'done' && data?.conversationId) { setConvId(data.conversationId); setParams({ conv: data.conversationId }) }
  }

  const send = async () => {
    const text = input.trim()
    if (!text || busy) return
    setInput('')
    const history = msgs.filter((m) => m.text).map((m) => ({ role: m.role, content: m.text }))
    setMsgs((m) => [...m, { role: 'user', text }, { role: 'assistant', text: '', thinking: '', tools: [], streaming: true }])
    const ctl = new AbortController()
    abort.current = ctl
    const context = share ? {
      ref: ctxRef || undefined, word: ctxWord || undefined,
      panelKinds: [...new Set(getDock()?.panels.map((x) => x.api.component) ?? [])],
    } : undefined
    const body = { conversationId: convId ?? undefined, messages: convId ? [{ role: 'user', content: text }] : [...history, { role: 'user', content: text }], model, context }
    try {
      const events = mock ? mockStream(text, model, ctl.signal) : sse(await api.chat(body, ctl.signal))
      for await (const e of events) handle(e)
    } catch (e) {
      if (!ctl.signal.aborted) patchLast(() => ({ error: { kind: 'connection', message: (e as Error).message } }))
    } finally {
      patchLast(() => ({ streaming: false, stopped: ctl.signal.aborted }))
      abort.current = null
      if (!mock) loadConvs()
    }
  }
  const stop = () => abort.current?.abort()
  const newChat = () => { stop(); setMsgs([]); setConvId(null); setParams({ conv: undefined }); box.current?.focus() }
  const open = (id: number) => { stop(); setMsgs([]); setConvId(null); if (id === p.conv) loadConv(id); else setParams({ conv: id }) }
  const remove = (id: number) => api.deleteConversation(id).then(() => { if (id === convId) newChat(); loadConvs() })

  // keep the newest content in view while streaming, unless the reader scrolled up
  const scroller = useRef<HTMLDivElement>(null)
  const pinned = useRef(true)
  useEffect(() => { const el = scroller.current; if (el && pinned.current) el.scrollTop = el.scrollHeight }, [msgs])

  const [picker, setPicker] = useState(false)
  const pickBtn = useRef<HTMLButtonElement>(null)
  const removeKey = () => api.deleteApiKey().then(refresh)
  const who = status.method === 'apikey' ? 'API key' : status.account?.organization || status.account?.email || 'Signed in'

  return (
    <>
      <header className="panel-header">
        <button className="icon-btn" aria-pressed={side} aria-label="Conversations" title="Conversations" onClick={() => setSide(!side)}><PanelLeft size={16} strokeWidth={1.75} /></button>
        <button ref={pickBtn} className="btn ghost strong" aria-haspopup="menu" aria-expanded={picker} title="Model" onClick={() => setPicker(!picker)}>
          {MODELS[model]?.[0] ?? model}<ChevronDown size={14} strokeWidth={1.75} />
        </button>
        <span className="spacer" />
        {MOCK_ALLOWED && <MockToggle on={mock} set={setMock} />}
        <span className="chip plain acct" title={status.method === 'apikey' ? 'Using the API key in your system keyring' : `Signed in with Anthropic${status.account?.email ? ` as ${status.account.email}` : ''}`}>
          {status.signedIn ? <Check size={12} strokeWidth={2} /> : null}{status.signedIn ? who : 'Not signed in'}
        </span>
        {status.method === 'apikey' && <HoldButton label="Remove API key" onConfirm={removeKey}><KeyRound size={14} strokeWidth={1.75} /></HoldButton>}
        <button className="icon-btn" aria-label="New conversation" title="New conversation" onClick={newChat}><MessageSquarePlus size={16} strokeWidth={1.75} /></button>
      </header>
      <Popover open={picker} anchor={pickBtn.current} onClose={() => setPicker(false)}>
        <div className="menu" role="menu">
          {status.models.map((m) => (
            <button key={m} role="menuitemradio" aria-checked={m === model} className="menu-item tall" onClick={() => { setSettings({ assistantModel: m }); setPicker(false) }}>
              <span className="stack"><span>{MODELS[m]?.[0] ?? m}</span><span className="muted small">{MODELS[m]?.[1] ?? m}</span></span>
              {m === model && <Check className="push" size={14} strokeWidth={2} />}
            </button>
          ))}
        </div>
      </Popover>
      <div className="chat-layout" data-side={side}>
        {side && (
          <aside className="conv-side">
            <button className="btn" onClick={newChat}><MessageSquarePlus size={14} strokeWidth={1.75} />New conversation</button>
            <div className="conv-list">
              {convs.map((c) => (
                <div key={c.id} className="conv-row" aria-current={c.id === convId}>
                  <button className="conv-open" onClick={() => open(c.id)}>
                    <span className="clamp-1">{c.title || 'Untitled'}</span>
                    <span className="muted small">{new Date(c.updated).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })} · {MODELS[c.model]?.[0] ?? c.model}</span>
                  </button>
                  <HoldButton label="Delete conversation" ms={900} onConfirm={() => remove(c.id)}><Trash2 size={13} strokeWidth={1.75} /></HoldButton>
                </div>
              ))}
              {!convs.length && <p className="muted small pad">No conversations yet.</p>}
            </div>
          </aside>
        )}
        <div className="chat-main">
          <div className="chat-scroll" ref={scroller} onScroll={(e) => { const el = e.currentTarget; pinned.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40 }}>
            <Handoff loading={loadingConv} skeleton={<SkeletonLines widths={[60, 90, 80, 40]} />}>
              {!msgs.length ? (
                <div className="chat-empty">
                  <Sparkles size={20} strokeWidth={1.5} />
                  <p>Ask about {ctxRef || 'a passage'}{ctxWord ? `, ${ctxWord}` : ''}, a person, a place or a theme.</p>
                  <div className="chips">
                    {[`What is the main point of ${ctxRef || 'Romans 8'}?`, 'Who was Melchizedek?', `Which words in ${ctxRef || 'John 1:1'} are worth a word study?`].map((s) => (
                      <button key={s} className="chip action" onClick={() => { setInput(s); box.current?.focus() }}>{s}</button>
                    ))}
                  </div>
                </div>
              ) : msgs.map((m, i) => (m.role === 'user'
                ? <div key={i} className="msg user"><p>{m.text}</p></div>
                : <AssistantMsg key={i} m={m} panelId={panelId} onRetry={refresh} />))}
            </Handoff>
          </div>
          <div className="composer">
            {(ctxRef || ctxWord) && (
              <button className="chip action ctx-chip" aria-pressed={share} onClick={() => setShare(!share)}
                title={share ? 'Claude sees what you are reading. Click to stop sharing it.' : 'Not shared. Click to share what you are reading.'}>
                {share ? 'Sharing' : 'Not sharing'}: {[ctxRef, ctxWord].filter(Boolean).join(' · ')}
              </button>
            )}
            <div className="composer-box">
              <textarea ref={box} rows={1} value={input} placeholder="Ask about the Bible…" aria-label="Message"
                onChange={(e) => { setInput(e.target.value); e.currentTarget.style.height = 'auto'; e.currentTarget.style.height = `${Math.min(e.currentTarget.scrollHeight, 180)}px` }}
                onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }} />
              {busy ? (
                <button className="icon-btn send" aria-label="Stop" title="Stop" onClick={stop}><SquareStop size={16} strokeWidth={1.75} /></button>
              ) : (
                <button className="icon-btn send primary" aria-label="Send" title="Send (Enter)" disabled={!input.trim()} onClick={send}><ArrowUp size={16} strokeWidth={2} /></button>
              )}
            </div>
          </div>
        </div>
      </div>
    </>
  )
}

function AssistantMsg({ m, panelId, onRetry }: { m: Asst; panelId: string; onRetry: () => void }) {
  return (
    <div className="msg assistant" aria-busy={m.streaming}>
      {m.thinking && (
        <details className="thinking">
          <summary>{m.streaming && !m.text ? 'Thinking…' : 'Thought process'}</summary>
          <p>{m.thinking}</p>
        </details>
      )}
      {m.tools.length > 0 && (
        <div className="tool-chips">
          {m.tools.map((t) => {
            const state = t.state === 'run' && !m.streaming ? 'cut' : t.state // stopped or failed mid-tool
            return (
              <span key={t.id} className="tool-chip" data-state={state}>
                {state === 'run' ? <span className="spinner tiny" /> : state === 'ok' ? <Check size={12} strokeWidth={2} /> : state === 'error' ? <CircleX size={12} strokeWidth={2} /> : null}
                {(TOOL_LABEL[t.name] ?? (() => t.name))(t.input)}{state === 'run' ? '…' : ''}
              </span>
            )
          })}
        </div>
      )}
      {m.fallback && <p className="muted small">Answered by {MODELS[m.fallback.to]?.[0] ?? m.fallback.to} ({MODELS[m.fallback.from]?.[0] ?? m.fallback.from} declined).</p>}
      {m.text && <ChatMarkdown text={m.text} streaming={m.streaming} panelId={panelId} />}
      {m.streaming && !m.text && !m.thinking && !m.tools.length && <span className="typing" aria-label="Waiting for Claude"><i /><i /><i /></span>}
      {m.refusal && (
        <div className="msg-note">Claude declined to answer this.{m.refusal.explanation ? ` ${m.refusal.explanation}` : ''} Try rephrasing the question.</div>
      )}
      {m.error && (
        <div className="msg-note danger">
          {m.error.kind === 'auth' ? 'The sign-in or API key was not accepted.' : m.error.kind === 'rate_limit' ? 'Too many requests just now; try again in a moment.'
            : m.error.kind === 'permission' ? 'This account may not use that model.' : m.error.message || 'Something went wrong.'}
          {m.error.kind === 'auth' && <button className="link-btn" onClick={onRetry}>Check sign-in</button>}
        </div>
      )}
      {m.stopped && <p className="muted small">Stopped.</p>}
    </div>
  )
}

// ---- markdown with study links -----------------------------------------------------------------------------

const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]!)
const inline = (s: string) => esc(s)
  .replace(/`([^`]+)`/g, '<code>$1</code>')
  .replace(/\[\[ref:([^\]|]+?)(?:\|([^\]]+))?\]\]/g, (_, r, l) => `<button class="ref-link" data-ref="${r.trim()}">${(l ?? r).trim()}</button>`)
  .replace(/\[\[res:([^\]|]+?)\|([^\]]+)\]\]/g, (_, id, l) => `<button class="res-link" data-res="${id.trim()}">${l.trim()}</button>`)
  .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
  .replace(/(^|[^*\w])\*(?!\s)(.+?)\*(?!\w)/g, '$1<em>$2</em>')
const BLOCK = /^(```|#{1,6}\s|\s*[-*+]\s+|\s*\d+[.)]\s+|>|\s*([-*_])\2{2,}\s*$)/

/**
 * Small, escaped-first Markdown for answers: fenced code, headings, lists, quotes, rules, paragraphs; **bold**, *italic*,
 * `code`, and the study tokens `[[ref:John 3:16]]` / `[[res:<id>|<label>]]` as buttons.
 * ponytail: no tables or nested lists; add them if answers lean on them.
 */
export function chatMd(src: string): string {
  const lines = src.split('\n'), out: string[] = []
  let i = 0
  const run = (re: RegExp) => { const items: string[] = []; while (i < lines.length && re.test(lines[i])) items.push(lines[i++].replace(re, '')); return items }
  while (i < lines.length) {
    const l = lines[i]
    if (/^```/.test(l)) {
      const buf: string[] = []
      for (i++; i < lines.length && !/^```/.test(lines[i]); i++) buf.push(lines[i])
      i++
      out.push(`<pre><code>${esc(buf.join('\n'))}</code></pre>`)
    } else if (/^#{1,6}\s/.test(l)) {
      const n = Math.min(6, l.indexOf(' ') + 3)
      out.push(`<h${n}>${inline(l.replace(/^#+\s+/, ''))}</h${n}>`)
      i++
    } else if (/^\s*[-*+]\s+/.test(l) && !/^\s*([-*_])\1{2,}\s*$/.test(l)) out.push(`<ul>${run(/^\s*[-*+]\s+/).map((x) => `<li>${inline(x)}</li>`).join('')}</ul>`)
    else if (/^\s*\d+[.)]\s+/.test(l)) out.push(`<ol>${run(/^\s*\d+[.)]\s+/).map((x) => `<li>${inline(x)}</li>`).join('')}</ol>`)
    else if (/^>/.test(l)) out.push(`<blockquote>${run(/^>\s?/).map(inline).join('<br>')}</blockquote>`)
    else if (/^\s*([-*_])\1{2,}\s*$/.test(l)) { out.push('<hr>'); i++ }
    else if (!l.trim()) i++
    else {
      const para: string[] = []
      while (i < lines.length && lines[i].trim() && !BLOCK.test(lines[i])) para.push(lines[i++])
      out.push(`<p>${para.map(inline).join('<br>')}</p>`)
    }
  }
  return out.join('')
}

function ChatMarkdown({ text, streaming, panelId }: { text: string; streaming: boolean; panelId: string }) {
  // a link token still arriving is held back rather than flashing as raw brackets
  const html = chatMd(streaming ? text.replace(/\[\[[^\]]*\]?$/, '') : text)
  const [tip, setTip] = useState<{ el: HTMLElement; ref: string } | null>(null)
  const timer = useRef(0)
  useEffect(() => () => clearTimeout(timer.current), [])
  const click = (e: React.MouseEvent) => {
    const el = (e.target as Element).closest<HTMLElement>('[data-ref], [data-res]')
    if (!el) return
    if (el.dataset.ref) api.parse(el.dataset.ref).then((p) => p.ok && navigateFrom(panelId, p.ref))
    else if (el.dataset.res) openResource(el.dataset.res)
  }
  const over = (e: React.PointerEvent) => {
    const el = (e.target as Element).closest<HTMLElement>('[data-ref]')
    clearTimeout(timer.current)
    if (!el) return setTip(null)
    if (tip?.el !== el) timer.current = window.setTimeout(() => setTip({ el, ref: el.dataset.ref! }), 220)
  }
  return (
    <>
      <div className="md chat-md" onClick={click} onPointerOver={over} onPointerLeave={() => { clearTimeout(timer.current); setTip(null) }}
        dangerouslySetInnerHTML={{ __html: html }} />
      {tip && <RefTip el={tip.el} text={tip.ref} />}
    </>
  )
}

function RefTip({ el, text }: { el: HTMLElement; text: string }) {
  const [ref, setRef] = useState<{ ref: Ref; display: string } | null>(null)
  useEffect(() => { api.parse(text).then((p) => p.ok && setRef(p)).catch(() => {}) }, [text])
  return ref ? <RefTipBody el={el} r={ref} /> : null
}
function RefTipBody({ el, r }: { el: HTMLElement; r: { ref: Ref; display: string } }) {
  const t = usePassageText(r.ref)
  return (
    <Popover open={!!t} anchor={el} side="top" hover>
      <div className="verse-tip"><strong>{r.display}</strong><p>{t.length > 600 ? t.slice(0, 600) + '…' : t}</p></div>
    </Popover>
  )
}

/** `[[res:…]]`: pdf:<book>#<page> → the PDF reader; Factbook keys (person:…, lemma:…) → Factbook; a Bible id → Bible; else Library. */
function openResource(id: string) {
  const pdf = /^pdf:(\d+)(?:#(\d+))?$/.exec(id)
  if (pdf) return void openBook(Number(pdf[1]), Number(pdf[2] ?? 1))
  if (/^(person|place|event|lemma|book):/.test(id)) return void openFactbook(id)
  if (useStore.getState().bibles.some((b) => b.id === id)) return void openBible(id)
  openTool('library')
}

// ---- stream readers ----------------------------------------------------------------------------------------

/** text/event-stream → {ev, data} (the backend sends `event: <type>\ndata: <json>\n\n`). */
async function* sse(body: ReadableStream<Uint8Array>): AsyncGenerator<Ev> {
  const reader = body.getReader(), dec = new TextDecoder()
  let buf = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buf += dec.decode(value, { stream: true }).replace(/\r\n/g, '\n')
    let cut
    while ((cut = buf.indexOf('\n\n')) >= 0) {
      const chunk = buf.slice(0, cut)
      buf = buf.slice(cut + 2)
      let ev = 'message', data = ''
      for (const line of chunk.split('\n')) {
        if (line.startsWith('event:')) ev = line.slice(6).trim()
        else if (line.startsWith('data:')) data += line.slice(5).trim()
      }
      try { yield { ev, data: data ? JSON.parse(data) : null } } catch { /* a malformed event is skipped */ }
    }
  }
}

/** Assistant content blocks (stored history) → display messages; tool-result turns fold into the answer they feed. */
function fromHistory(messages: { role: string; content: unknown }[]): Msg[] {
  const out: Msg[] = []
  for (const m of messages) {
    const blocks = typeof m.content === 'string' ? [{ type: 'text', text: m.content }] : (m.content as any[]) ?? []
    if (m.role === 'user') {
      const text = blocks.filter((b) => b.type === 'text' && !String(b.text).startsWith('<app_context>')).map((b) => b.text).join('\n')
      if (text) out.push({ role: 'user', text })
      continue
    }
    let last = out[out.length - 1]
    if (last?.role !== 'assistant') out.push(last = { role: 'assistant', text: '', thinking: '', tools: [], streaming: false })
    const a = last as Asst
    for (const b of blocks) {
      if (b.type === 'thinking' && b.thinking) a.thinking += b.thinking
      else if (b.type === 'text') a.text += b.text
      else if (b.type === 'tool_use') a.tools.push({ id: b.id, name: b.name, input: b.input ?? {}, state: 'ok' })
    }
  }
  return out
}

const wait = (ms: number, signal: AbortSignal) => new Promise<void>((ok, fail) => {
  const t = setTimeout(ok, ms)
  signal.addEventListener('abort', () => { clearTimeout(t); fail(new DOMException('aborted', 'AbortError')) }, { once: true })
})
/** Simulated SSE for the UI (no network). Ask with "refuse" or "error" in the text to see those states. */
async function* mockStream(q: string, model: string, signal: AbortSignal): AsyncGenerator<Ev> {
  const words = (s: string) => s.match(/\S+\s*/g) ?? []
  for (const w of words('The question is about God’s love in John 3. I should read the passage, then check how the theme runs through Romans.')) {
    await wait(25, signal); yield { ev: 'thinking', data: { text: w } }
  }
  if (/refuse/i.test(q)) { yield { ev: 'refusal', data: { category: null, explanation: 'This request was declined (simulated).' } }; yield { ev: 'done', data: { conversationId: null, stopReason: 'refusal', model } }; return }
  yield { ev: 'tool_use', data: { id: 't1', name: 'get_passage', input: { ref: 'John 3:16-17' } } }
  await wait(700, signal); yield { ev: 'tool_result', data: { id: 't1', name: 'get_passage', isError: false } }
  yield { ev: 'tool_use', data: { id: 't2', name: 'search_bible', input: { query: 'love of God' } } }
  await wait(900, signal); yield { ev: 'tool_result', data: { id: 't2', name: 'search_bible', isError: false } }
  if (/error/i.test(q)) { yield { ev: 'error', data: { kind: 'rate_limit', message: 'Simulated rate limit' } }; yield { ev: 'done', data: { conversationId: null, stopReason: 'error', model } }; return }
  const answer = `## God’s love in John 3\n\nIn [[ref:John 3:16]] the **scope** of God’s love is *the world*, and its measure is the gift of the Son. ` +
    `Verse 17 adds the purpose: not condemnation but rescue ([[ref:John 3:17]]).\n\nThe same logic runs through Paul:\n\n` +
    `- [[ref:Rom 5:8]]: love shown *while we were still sinners*\n- [[ref:Rom 8:38-39]]: nothing can separate us from it\n- [[ref:1 John 4:9-10|1 John 4:9–10]]: love defined by the sending of the Son\n\n` +
    `> For God so loved the world…\n\nThe Greek verb is \`ἀγαπάω\` (G25); see [[res:BSB|the Berean Standard Bible]] or the [[res:lemma:G25|Factbook entry]] for its use across the New Testament.`
  for (const w of words(answer.replace(/\n/g, '\n '))) { await wait(18, signal); yield { ev: 'text', data: { text: w.replace(/\n /g, '\n') } } }
  yield { ev: 'done', data: { conversationId: null, stopReason: 'end_turn', model } }
}
