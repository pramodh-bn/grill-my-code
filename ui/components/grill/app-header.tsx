import { DemoBadge } from './demo-badge'

export function AppHeader({ isDemo, onHome }: { isDemo: boolean; onHome: () => void }) {
  return (
    <header className="border-b border-border">
      <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
        <button
          type="button"
          onClick={onHome}
          className="flex items-center gap-2 rounded-sm font-mono text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          <span aria-hidden="true" className="rounded-sm bg-foreground px-1.5 py-0.5 text-background">
            {'>_'}
          </span>
          grill-me-on-my-code
        </button>
        <div className="flex items-center gap-4">
          <a
            href="https://asi1.ai/ai/grillmycode"
            target="_blank"
            rel="noreferrer noopener"
            className="hidden rounded-sm font-mono text-xs text-muted-foreground underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring sm:inline"
          >
            @grillmycode in ASI:One ↗
          </a>
          {isDemo && <DemoBadge label="Demo mode · no live backend" />}
        </div>
      </div>
    </header>
  )
}
