'use client'

import { useState } from 'react'
import { Loader2, Terminal } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { runSandbox } from '@/lib/interview/adapter'
import type { SandboxResult } from '@/lib/interview/types'
import { cn } from '@/lib/utils'

function summarize(result: SandboxResult): string {
  if (!result.ran) return `Not run: ${result.reason ?? 'unavailable'}`
  if (result.timedOut) return `Timed out after ${result.durationSeconds}s`
  const combined = `${result.stdout ?? ''}\n${result.stderr ?? ''}`
  const tests = combined.match(/Ran (\d+) tests?/)
  if (result.exitCode === 0) {
    return tests
      ? `Passed: ran ${tests[1]} tests in ${result.durationSeconds}s (exit 0)`
      : `Passed in ${result.durationSeconds}s (exit 0)`
  }
  if (combined.includes('ModuleNotFoundError')) {
    return `Failed: a Python dependency is missing in the VM (exit ${result.exitCode}, ${result.durationSeconds}s)`
  }
  return `Failed: exit ${result.exitCode} in ${result.durationSeconds}s`
}

export function SandboxPanel({ sessionId }: { sessionId: string }) {
  const [running, setRunning] = useState(false)
  const [result, setResult] = useState<SandboxResult | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function handleRun() {
    setRunning(true)
    setError(null)
    try {
      setResult(await runSandbox(sessionId))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Sandbox request failed.')
    } finally {
      setRunning(false)
    }
  }

  const output = `${result?.stdout ?? ''}\n${result?.stderr ?? ''}`.trim()

  return (
    <section aria-labelledby="sandbox-heading" className="flex flex-col gap-3 rounded-md border border-border bg-card p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Terminal className="size-4 text-muted-foreground" aria-hidden="true" />
          <h2 id="sandbox-heading" className="text-sm font-medium">
            Luxor sandbox check
          </h2>
        </div>
        <Button type="button" variant="outline" size="sm" onClick={handleRun} disabled={running}>
          {running ? (
            <>
              <Loader2 className="animate-spin" aria-hidden="true" />
              Running in VM…
            </>
          ) : result ? (
            'Run again'
          ) : (
            'Run sandbox check'
          )}
        </Button>
      </div>
      <p className="text-sm leading-relaxed text-muted-foreground">
        Runs the pinned commit&apos;s check in a fresh Luxor Linux VM. Nothing executes in your browser.
      </p>
      {error && (
        <p className="text-sm text-destructive" role="alert">
          {error}
        </p>
      )}
      {result && (
        <div className="flex flex-col gap-2 rounded-md border border-border bg-muted/50 p-3 font-mono text-xs">
          <p
            className={cn(
              'font-medium',
              !result.ran && 'text-muted-foreground',
              result.ran && result.exitCode === 0 && 'text-primary',
              result.ran && result.exitCode !== 0 && 'text-destructive',
            )}
          >
            {summarize(result)}
          </p>
          {result.command && (
            <p className="text-muted-foreground">
              Command: <span className="text-foreground">{result.command}</span>
            </p>
          )}
          {output && (
            <pre className="max-h-40 overflow-auto whitespace-pre-wrap break-words text-foreground/80">
              {output.slice(-600)}
            </pre>
          )}
        </div>
      )}
    </section>
  )
}
