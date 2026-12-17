// The dockview workspace: panel registry, custom tab (with link-set badge), group header actions.
import {
  DockviewReact, type DockviewApi, type DockviewTheme, type IDockviewHeaderActionsProps, type IDockviewPanelHeaderProps,
} from 'dockview-react'
import { BookOpen, Home, Maximize2, Minimize2, PanelTop, PictureInPicture2, Plus, Search, Unlink, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { BiblePanel } from '../panels/BiblePanel'
import { HomePanel } from '../panels/HomePanel'
import { usePanelParams, usePanelTitle } from '../panels/hooks'
import { NewTabPanel } from '../panels/NewTabPanel'
import { fmtRef, openGo, useStore } from '../store'
import type { LinkSet, PanelParams } from '../types'
import { GlideIndicator } from '../ui/GlideIndicator'
import { Popover } from '../ui/Popover'
import { getDock, newTab, openBible, setPanelLink } from '../workspace'

// All colours come from our tokens (styles/dock.css); nothing of dockview's stock themes is used.
const theme: DockviewTheme = { name: 'telos', className: 'dockview-theme-telos', gap: 6, dndOverlayMounting: 'absolute', dndPanelOverlay: 'group' }
const ICONS = { bible: BookOpen, home: Home, newtab: PanelTop } as Record<string, typeof Home>
const SETS: (LinkSet | null)[] = ['A', 'B', 'C', null]

function PanelTab({ api, params }: IDockviewPanelHeaderProps<PanelParams>) {
  const p = usePanelParams(api, params)
  const title = usePanelTitle(api)
  const linkSets = useStore((s) => s.linkSets)
  const [menu, setMenu] = useState(false)
  const badge = useRef<HTMLButtonElement>(null)
  const Icon = ICONS[api.component] ?? PanelTop
  const link = (ls: LinkSet | null) => {
    const panel = getDock()?.getPanel(api.id)
    if (panel) setPanelLink(panel, ls)
    setMenu(false)
  }
  return (
    <div className="tab" onAuxClick={(e) => e.button === 1 && api.close()}>
      <Icon size={14} strokeWidth={1.75} />
      <span className="tab-title">{title}</span>
      {api.component === 'bible' && (
        <>
          <button ref={badge} className="link-badge" data-set={p.linkSet ?? 'none'} aria-haspopup="menu"
            title={p.linkSet ? `Link set ${p.linkSet}` : 'Not linked'} onClick={() => setMenu(!menu)}>
            {p.linkSet ?? <Unlink size={10} strokeWidth={2} />}
          </button>
          <Popover open={menu} anchor={badge.current} onClose={() => setMenu(false)} align="center">
            <div className="menu" role="menu">
              <div className="menu-title">Link set</div>
              {SETS.map((ls) => (
                <button key={ls ?? 'none'} role="menuitemradio" aria-checked={p.linkSet === ls} className="menu-item" onClick={() => link(ls)}>
                  <span className="link-badge" data-set={ls ?? 'none'}>{ls ?? <Unlink size={10} strokeWidth={2} />}</span>
                  <span>{ls ? `Set ${ls}` : 'Not linked'}</span>
                  <span className="muted push">{ls ? fmtRef(linkSets[ls]) || 'empty' : ''}</span>
                </button>
              ))}
            </div>
          </Popover>
        </>
      )}
      <button className="tab-close" aria-label={`Close ${title}`} onClick={() => api.close()}><X size={13} strokeWidth={1.75} /></button>
    </div>
  )
}

/** Micro-interaction 4 on the tab strip: one underline per group that glides to the active tab. */
function TabUnderline({ group, activePanel, panels }: IDockviewHeaderActionsProps) {
  const [scrolled, setScrolled] = useState(0)
  const active = () => group.element.querySelector('.dv-tab.dv-active-tab')
  useEffect(() => {
    // keep the active tab visible in a crowded strip, and follow the strip when it scrolls
    active()?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
    const strip = group.element.querySelector('.dv-tabs-container')
    const onScroll = () => setScrolled((n) => n + 1)
    strip?.addEventListener('scroll', onScroll, { passive: true })
    return () => strip?.removeEventListener('scroll', onScroll)
  }, [group, activePanel?.id])
  return (
    <GlideIndicator className="tab-underline" watch={`${activePanel?.id}/${panels.map((p) => p.id).join()}/${scrolled}`} getTarget={active} />
  )
}

function LeftActions({ group }: IDockviewHeaderActionsProps) {
  return (
    <div className="group-actions">
      <button className="icon-btn small" aria-label="New tab" title="New tab (Ctrl+T)" onClick={() => newTab(group)}><Plus size={14} strokeWidth={1.75} /></button>
    </div>
  )
}

function RightActions({ api, containerApi, group }: IDockviewHeaderActionsProps) {
  const [, tick] = useState(0)
  useEffect(() => {
    const again = () => tick((n) => n + 1)
    const subs = [containerApi.onDidMaximizedGroupChange(again), api.onDidLocationChange(again)]
    return () => subs.forEach((d) => d.dispose())
  }, [api, containerApi])
  const floating = api.location.type === 'floating'
  const max = api.isMaximized()
  const dockBack = () => {
    const home = containerApi.groups.find((g) => g.api.location.type === 'grid')
    if (home) api.moveTo({ group: home, position: 'right' })
  }
  return (
    <div className="group-actions">
      {floating ? (
        <button className="icon-btn small" aria-label="Dock panel" title="Dock back into the workspace" onClick={dockBack}><PanelTop size={14} strokeWidth={1.75} /></button>
      ) : (
        <>
          <button className="icon-btn small" aria-label="Float panel" title="Float" onClick={() => containerApi.addFloatingGroup(group, { width: 520, height: 440, x: 96, y: 72 })}>
            <PictureInPicture2 size={14} strokeWidth={1.75} />
          </button>
          <button className="icon-btn small" aria-label={max ? 'Restore' : 'Maximize'} title={max ? 'Restore' : 'Maximize'} onClick={() => (max ? api.exitMaximized() : api.maximize())}>
            {max ? <Minimize2 size={14} strokeWidth={1.75} /> : <Maximize2 size={14} strokeWidth={1.75} />}
          </button>
        </>
      )}
    </div>
  )
}

function Watermark() {
  return (
    <div className="watermark">
      <p className="muted">Nothing open</p>
      <div className="row-gap">
        <button className="btn primary" onClick={() => openBible()}><BookOpen size={14} strokeWidth={1.75} />Open Bible</button>
        <button className="btn" onClick={() => openGo()}><Search size={14} strokeWidth={1.75} />Go to…</button>
      </div>
    </div>
  )
}

const components = { bible: BiblePanel, home: HomePanel, newtab: NewTabPanel }

export function Dock({ onReady }: { onReady: (api: DockviewApi) => void }) {
  return (
    <DockviewReact
      className="dock"
      theme={theme}
      components={components}
      defaultTabComponent={PanelTab}
      prefixHeaderActionsComponent={TabUnderline}
      leftHeaderActionsComponent={LeftActions}
      rightHeaderActionsComponent={RightActions}
      watermarkComponent={Watermark}
      floatingGroupBounds="boundedWithinViewport"
      floatingGroupDragHandle="tabbar"
      getTabContextMenuItems={() => ['close', 'closeOthers', 'separator', 'maximize', 'float']}
      onReady={(e) => onReady(e.api)}
    />
  )
}
