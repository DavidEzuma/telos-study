// Reading plans (Logos v52 Reading Plan Manager, research §8): manager grouped Today / Anytime / Later / Archived,
// a create wizard, and a plan view with per-session toggles, "Skip to latest", archive and hold-to-delete.
import type { IDockviewPanelProps } from 'dockview-react'
import { Archive, ArchiveRestore, ArrowLeft, CalendarCheck, FastForward, Plus, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import { bumpMarks, useStore } from '../store'
import type { PanelParams, Plan, PlanGroups, PlanTemplate } from '../types'
import { Ring } from '../ui/charts'
import { HoldButton, ProgressButton, Toggle } from '../ui/controls'
import { Handoff, SkeletonLines } from '../ui/effects'
import { defaultBible } from '../workspace'
import { SessionRefs } from './HomePanel'
import { usePanelParams } from './hooks'

const GROUPS: [keyof PlanGroups, string][] = [['today', 'Today'], ['anytime', 'Anytime'], ['later', 'Later'], ['archived', 'Archived']]
const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'] // backend: 0 = Monday
const fmtDate = (iso: string | null) => (iso ? new Date(iso + 'T00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : '')
const today = () => new Date().toLocaleDateString('en-CA') // local YYYY-MM-DD

function subtitle(p: Plan) {
  if (p.group === 'archived') return p.done === p.total ? 'Finished' : `Archived · ${p.done} of ${p.total}`
  if (p.group === 'later') return `Starts ${fmtDate(p.start)}`
  const bits = [`${p.done} of ${p.total} read`]
  if (p.behind) bits.push(`${p.behind} behind`)
  if (p.group === 'anytime') bits.push('no dates')
  return bits.join(' · ')
}

export function PlansPanel({ api: panel, params }: IDockviewPanelProps<PanelParams>) {
  const p = usePanelParams(panel, params)
  const show = (plan?: number | 'new') => panel.updateParameters({ ...p, plan })
  if (p.plan === 'new') return <Wizard onDone={(id) => show(id)} onCancel={() => show()} />
  if (typeof p.plan === 'number') return <PlanView key={p.plan} id={p.plan} onBack={() => show()} />
  return <Manager onOpen={show} />
}

function Manager({ onOpen }: { onOpen: (plan: number | 'new') => void }) {
  const [groups, setGroups] = useState<PlanGroups | null>(null)
  const [failed, setFailed] = useState(false)
  const marks = useStore((s) => s.marks)
  useEffect(() => { api.plans().then(setGroups, () => setFailed(true)) }, [marks])
  const empty = groups && GROUPS.every(([g]) => !groups[g].length)
  return (
    <div className="panel">
      <header className="panel-header">
        <span className="panel-heading">Reading plans</span>
        <span className="spacer" />
        <button className="btn primary" onClick={() => onOpen('new')}><Plus size={14} strokeWidth={1.75} />New plan</button>
      </header>
      <div className="panel-body">
        <div className="plans">
          {failed && <p className="muted pad">Plans could not be loaded.</p>}
          <Handoff loading={!groups && !failed} skeleton={<SkeletonLines widths={[40, 90, 84, 40, 88]} />}>
            {empty && (
              <div className="empty">
                <CalendarCheck size={22} strokeWidth={1.5} />
                <p>Read through the Bible on a schedule that suits you.</p>
                <button className="btn primary" onClick={() => onOpen('new')}>Start a reading plan</button>
              </div>
            )}
            {groups && GROUPS.filter(([g]) => groups[g].length).map(([g, label]) => (
              <section key={g} className="plan-group">
                <div className="menu-title">{label}</div>
                {groups[g].map((pl) => (
                  <button key={pl.id} className="plan-row" onClick={() => onOpen(pl.id)}>
                    <Ring percent={pl.percent} />
                    <span className="stack">
                      <strong>{pl.name}</strong>
                      <span className="muted small">{subtitle(pl)}</span>
                    </span>
                    {g === 'today' && pl.due[0] && <span className="chip plain push clamp-1">{pl.due[0].refs.map((r) => r.display).join(', ')}</span>}
                  </button>
                ))}
              </section>
            ))}
          </Handoff>
        </div>
      </div>
    </div>
  )
}

function Wizard({ onDone, onCancel }: { onDone: (id: number) => void; onCancel: () => void }) {
  const bibles = useStore((s) => s.bibles).filter((b) => !b.hasTokens)
  const [templates, setTemplates] = useState<PlanTemplate[]>([])
  const [template, setTemplate] = useState('bible-year')
  const [name, setName] = useState('')
  const [anytime, setAnytime] = useState(false)
  const [start, setStart] = useState(today())
  const [days, setDays] = useState([0, 1, 2, 3, 4, 5, 6])
  const [bible, setBible] = useState(defaultBible())
  const [range, setRange] = useState('Matt-John')
  const [sessions, setSessions] = useState(30)
  const [error, setError] = useState('')
  useEffect(() => { api.planTemplates().then(setTemplates).catch(() => {}) }, [])
  const t = templates.find((x) => x.id === template)
  const toggleDay = (d: number) => setDays(days.includes(d) ? days.filter((x) => x !== d) : [...days, d].sort())
  const create = async () => {
    setError('')
    try {
      const plan = await api.createPlan({
        template, name: name.trim() || undefined, start: anytime ? null : start || today(), days, bible,
        ...(template === 'custom' ? { range, sessions } : {}),
      })
      bumpMarks()
      setTimeout(() => onDone(plan.id), 700) // let the button show its check first
    } catch (e) {
      setError((e as Error).message)
      throw e
    }
  }
  return (
    <div className="panel">
      <header className="panel-header">
        <button className="icon-btn" aria-label="Back to plans" title="Back" onClick={onCancel}><ArrowLeft size={16} strokeWidth={1.75} /></button>
        <span className="panel-heading">New reading plan</span>
      </header>
      <div className="panel-body">
        <div className="plans wizard">
          <h3 className="section-title">1 · Choose a plan</h3>
          <div className="tpl-grid" role="radiogroup" aria-label="Plan template">
            {templates.map((x) => (
              <button key={x.id} role="radio" aria-checked={x.id === template} className="card tpl" onClick={() => setTemplate(x.id)}>
                <strong>{x.name}</strong>
                <span className="muted small">{x.description}</span>
                <span className="chip plain">{x.sessions ? `${x.sessions} sessions` : 'Your choice'}</span>
              </button>
            ))}
          </div>
          {template === 'custom' && (
            <div className="form-row">
              <label className="field grow"><span>Books or passages</span>
                <input className="input" value={range} onChange={(e) => setRange(e.target.value)} placeholder="NT · Matt-John · Rom; Gal · Ps 1-50" /></label>
              <label className="field"><span>Sessions</span>
                <input className="input num" type="number" min={1} max={2000} value={sessions} onChange={(e) => setSessions(Math.max(1, Number(e.target.value) || 1))} /></label>
            </div>
          )}

          <h3 className="section-title">2 · Set the pace</h3>
          <div className="setting">
            <span>Anytime<small>No dates: read the next session whenever you like</small></span>
            <Toggle label="Anytime" checked={anytime} onChange={setAnytime} />
          </div>
          {!anytime && (
            <>
              <label className="field"><span>Start date</span>
                <input className="input" type="date" value={start} onChange={(e) => setStart(e.target.value)} /></label>
              <div className="field"><span>Reading days</span>
                <div className="chips weekdays" role="group" aria-label="Reading days">
                  {WEEKDAYS.map((d, i) => (
                    <button key={d} className="chip action" aria-pressed={days.includes(i)} onClick={() => toggleDay(i)}>{d}</button>
                  ))}
                </div>
              </div>
            </>
          )}
          <div className="form-row">
            <label className="field grow"><span>Name</span>
              <input className="input" value={name} placeholder={t?.id === 'custom' ? `${range} in ${sessions} days` : t?.name} onChange={(e) => setName(e.target.value)} /></label>
            <label className="field"><span>Bible</span>
              <select className="input select" value={bible} onChange={(e) => setBible(e.target.value)}>
                {bibles.map((b) => <option key={b.id} value={b.id}>{b.id}</option>)}
              </select></label>
          </div>
          {error && <p className="danger small">{error}</p>}
          <div className="row-gap wizard-foot">
            <button className="btn ghost" onClick={onCancel}>Cancel</button>
            <ProgressButton disabled={!anytime && !days.length} onClick={create}>Create plan</ProgressButton>
          </div>
        </div>
      </div>
    </div>
  )
}

function PlanView({ id, onBack }: { id: number; onBack: () => void }) {
  const bibles = useStore((s) => s.bibles).filter((b) => !b.hasTokens)
  const [plan, setPlan] = useState<Plan | null>(null)
  const [failed, setFailed] = useState(false)
  const reload = () => api.plan(id).then(setPlan, () => setFailed(true))
  const changed = () => { reload(); bumpMarks() } // Home's cards and the manager follow
  const marks = useStore((s) => s.marks)
  useEffect(() => { reload() }, [id, marks])
  const list = useRef<HTMLDivElement>(null)
  // bring the first unread session into view once
  const scrolled = useRef(false)
  useEffect(() => {
    if (!plan || scrolled.current) return
    scrolled.current = true
    list.current?.querySelector('[data-done="false"]')?.scrollIntoView({ block: 'center' })
  }, [plan])

  if (failed) return <div className="panel"><div className="empty"><p>This plan no longer exists.</p><button className="btn" onClick={onBack}>All plans</button></div></div>
  const put = (body: Parameters<typeof api.putPlan>[1]) => api.putPlan(id, body).then((p) => { setPlan((old) => ({ ...p, sessions: old?.sessions })); bumpMarks() })
  const toggle = (day: number, done: boolean) => {
    // optimistic: the toggle squashes at once; the summary follows the reply
    setPlan((p) => p && { ...p, sessions: p.sessions?.map((s) => (s.day === day ? { ...s, done } : s)) })
    api.planDay(id, day, done).then(changed, reload)
  }
  const now = today()
  return (
    <div className="panel">
      <header className="panel-header">
        <button className="icon-btn" aria-label="Back to plans" title="All plans" onClick={onBack}><ArrowLeft size={16} strokeWidth={1.75} /></button>
        <span className="panel-heading">{plan?.name ?? 'Reading plan'}</span>
        <span className="spacer" />
        {plan && (
          <>
            <button className="icon-btn" aria-label={plan.archived ? 'Restore plan' : 'Archive plan'} title={plan.archived ? 'Restore' : 'Archive'}
              onClick={() => put({ archived: !plan.archived })}>
              {plan.archived ? <ArchiveRestore size={16} strokeWidth={1.75} /> : <Archive size={16} strokeWidth={1.75} />}
            </button>
            <HoldButton label="Delete plan" onConfirm={() => api.deletePlan(id).then(() => { bumpMarks(); onBack() })}><Trash2 size={14} strokeWidth={1.75} /></HoldButton>
          </>
        )}
      </header>
      <div className="panel-body">
        <div className="plans">
          <Handoff loading={!plan} skeleton={<SkeletonLines widths={[50, 92, 88, 90, 86]} />}>
            {plan && (
              <>
                <div className="plan-hero">
                  <Ring percent={plan.percent} size={56} />
                  <div className="stack">
                    <input className="plan-name" defaultValue={plan.name} aria-label="Plan name"
                      onBlur={(e) => e.target.value.trim() && e.target.value.trim() !== plan.name && put({ name: e.target.value.trim() })}
                      onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
                    <span className="muted small">
                      {subtitle(plan)}{plan.start ? ` · ${fmtDate(plan.start)} – ${fmtDate(plan.end)}` : ''}
                      {plan.days.length < 7 && plan.start ? ` · ${plan.days.map((d) => WEEKDAYS[d]).join(' ')}` : ''}
                    </span>
                  </div>
                  <span className="spacer" />
                  <select className="input select" aria-label="Bible" value={plan.bible ?? ''} onChange={(e) => put({ bible: e.target.value || null })}>
                    <option value="">Linked Bible</option>
                    {bibles.map((b) => <option key={b.id} value={b.id}>{b.id}</option>)}
                  </select>
                </div>
                {plan.behind > 0 && (
                  <div className="plan-behind">
                    <span>You are {plan.behind} session{plan.behind > 1 ? 's' : ''} behind.</span>
                    <ProgressButton onClick={() => api.skipToLatest(id).then(changed)}><FastForward size={14} strokeWidth={1.75} />Skip to latest</ProgressButton>
                  </div>
                )}
                <div className="session-list" ref={list}>
                  {plan.sessions?.map((s) => (
                    <div key={s.day} className="session-row" data-done={s.done} data-today={s.date === now} data-overdue={!s.done && !!s.date && s.date < now}>
                      <span className="session-day">
                        <strong>Day {s.day}</strong>
                        {s.date && <span className="muted small">{s.date === now ? 'Today' : fmtDate(s.date)}</span>}
                      </span>
                      <SessionRefs s={s} />
                      <Toggle label={`Day ${s.day} read`} checked={s.done} onChange={(v) => toggle(s.day, v)} />
                    </div>
                  ))}
                </div>
              </>
            )}
          </Handoff>
        </div>
      </div>
    </div>
  )
}
