import type { Lens } from './types'

export interface LensDefinition {
  id: Lens
  title: string
  summary: string
  /** True when the current CLI behaves this way today. Others are UI previews. */
  matchesCli: boolean
}

export const LENSES: LensDefinition[] = [
  {
    id: 'general',
    title: 'General',
    summary: 'Concrete defaults, limits, thresholds, fallbacks, and timeouts.',
    matchesCli: true,
  },
  {
    id: 'backend',
    title: 'Backend',
    summary: 'Server and service behavior: handlers, queues, retries, caches, and runtime limits.',
    matchesCli: true,
  },
  {
    id: 'frontend',
    title: 'Frontend',
    summary: 'Client behavior: debounce windows, page sizes, cache lifetimes, and UI limits.',
    matchesCli: true,
  },
  {
    id: 'security',
    title: 'Security',
    summary: 'Verified controls: token lifetimes, secret env names, input limits, error boundaries. No vulnerability claims.',
    matchesCli: true,
  },
  {
    id: 'system-design',
    title: 'Design defense',
    summary: 'Four line-verified architecture facts plus one ungraded reflection prompt.',
    matchesCli: true,
  },
]

export function getLens(id: Lens) {
  return LENSES.find((lens) => lens.id === id) ?? LENSES[0]
}
