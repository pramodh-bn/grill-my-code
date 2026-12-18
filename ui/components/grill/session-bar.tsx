import { getLens } from '@/lib/interview/lenses'
import type { Lens } from '@/lib/interview/types'
import { DemoBadge } from './demo-badge'

interface SessionBarProps {
  repoLabel: string
  lens: Lens
  provider: string
  commit: string
  elapsedSeconds: number
  isDemo: boolean
  modelRun?: { provider: string; model: string; latencyMs: number; completionTokens: number }
}

export function SessionBar({ repoLabel, lens, provider, commit, elapsedSeconds, isDemo, modelRun }: SessionBarProps) {
  const lensDef = getLens(lens)
  return (
    <div className="border-b border-border bg-card">
      <dl className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-2.5 font-mono text-xs sm:px-6">
        <div className="flex min-w-0 items-center gap-1.5">
          <dt className="text-muted-foreground">repo</dt>
          <dd className="truncate text-foreground">{repoLabel}</dd>
        </div>
        <div className="flex items-center gap-1.5">
          <dt className="text-muted-foreground">lens</dt>
          <dd className="flex items-center gap-1.5 text-foreground">
            {lensDef.title}
          </dd>
        </div>
        <div className="flex items-center gap-1.5">
          <dt className="text-muted-foreground">provider</dt>
          <dd className="text-foreground">{provider}</dd>
        </div>
        <div className="flex items-center gap-1.5">
          <dt className="text-muted-foreground">commit</dt>
          <dd className="text-foreground" title={commit}>
            {commit.slice(0, 7)}
          </dd>
        </div>
        <div className="flex items-center gap-1.5">
          <dt className="text-muted-foreground">generated in</dt>
          <dd className="tabular-nums text-foreground">{elapsedSeconds.toFixed(1)}s</dd>
        </div>
        {modelRun && (
          <div className="flex min-w-0 items-center gap-1.5" title={`${modelRun.completionTokens} completion tokens reported by provider`}>
            <dt className="text-muted-foreground">inference</dt>
            <dd className="max-w-72 truncate text-foreground">{modelRun.provider} · {modelRun.model} · {(modelRun.latencyMs / 1000).toFixed(2)}s</dd>
          </div>
        )}
        {isDemo && (
          <div className="ml-auto">
            <dt className="sr-only">Data source</dt>
            <dd>
              <DemoBadge />
            </dd>
          </div>
        )}
      </dl>
    </div>
  )
}
