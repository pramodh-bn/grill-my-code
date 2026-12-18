import { Button } from '@/components/ui/button'
import type { InterviewApiError, InterviewErrorCode } from '@/lib/interview/types'

const COPY: Record<InterviewErrorCode, { title: string; guidance: string; retryable: boolean }> = {
  invalid_repo: {
    title: 'Repository not reachable',
    guidance: 'Check the owner and name, and confirm the repository is public. Private repositories are never supported.',
    retryable: false,
  },
  rate_limited: {
    title: 'GitHub rate limit reached',
    guidance: 'The server has used its GitHub API allowance. Nothing was scored. Try again once the limit resets.',
    retryable: true,
  },
  no_supported_files: {
    title: 'No supported code files',
    guidance: 'This repository has no source files the scanner can read. Try a repository with application code.',
    retryable: false,
  },
  insufficient_facts: {
    title: 'Not enough verified facts',
    guidance: 'A question is only asked when its fact matches a source line exactly. Too few did, so no interview was created rather than padding it with guesses. If you selected a specialized lens, try General.',
    retryable: false,
  },
  provider_failure: {
    title: 'Question provider failed',
    guidance: 'Facts were found, but the service that words questions did not respond. Retrying usually works.',
    retryable: true,
  },
  session_expired: {
    title: 'Session expired',
    guidance: 'This interview session is no longer available. Start a new one — your answers were not graded.',
    retryable: false,
  },
}

function formatWait(seconds: number) {
  const minutes = Math.ceil(seconds / 60)
  return minutes <= 1 ? 'about a minute' : `about ${minutes} minutes`
}

export function ErrorPanel({ error, onRetry }: { error: InterviewApiError; onRetry?: () => void }) {
  const copy = COPY[error.code]
  return (
    <div role="alert" className="flex flex-col gap-3 rounded-md border border-destructive/40 bg-card p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-medium text-destructive">{copy.title}</h2>
        <code className="font-mono text-xs text-muted-foreground">{error.code}</code>
      </div>
      <p className="text-sm leading-relaxed">{error.message}</p>
      <p className="text-sm leading-relaxed text-muted-foreground">
        {copy.guidance}
        {error.retryAfterSeconds ? ` Limit resets in ${formatWait(error.retryAfterSeconds)}.` : ''}
      </p>
      {copy.retryable && onRetry && (
        <div>
          <Button variant="outline" onClick={onRetry}>
            Retry
          </Button>
        </div>
      )}
    </div>
  )
}
