import type { DockviewPanelApi } from 'dockview-react'
import { useEffect, useState } from 'react'
import type { PanelParams } from '../types'

/** Live panel params (tabs and panel bodies both re-render when updateParameters is called). */
export function usePanelParams(api: DockviewPanelApi, initial: PanelParams): PanelParams {
  const [params, setParams] = useState(initial)
  useEffect(() => {
    // we always call updateParameters with the complete params object, so the event payload is the new state
    const d = api.onDidParametersChange((next) => setParams(next as PanelParams))
    return () => d.dispose()
  }, [api])
  return params
}

export function usePanelTitle(api: DockviewPanelApi): string {
  const [title, setTitle] = useState(api.title ?? '')
  useEffect(() => {
    setTitle(api.title ?? '')
    const d = api.onDidTitleChange((e) => setTitle(e.title))
    return () => d.dispose()
  }, [api])
  return title
}
