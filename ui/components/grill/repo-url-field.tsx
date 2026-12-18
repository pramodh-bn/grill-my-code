'use client'

import { cn } from '@/lib/utils'

export const EXAMPLE_REPO = 'https://github.com/pramodh-bn/conversation-sparring'

interface RepoUrlFieldProps {
  value: string
  error: string | null
  showError: boolean
  disabled?: boolean
  onChange: (value: string) => void
  onBlur: () => void
}

export function RepoUrlField({ value, error, showError, disabled, onChange, onBlur }: RepoUrlFieldProps) {
  const invalid = showError && Boolean(error)
  return (
    <div className="flex flex-col gap-2">
      <label htmlFor="repo-url" className="text-sm font-medium">
        Public GitHub repository
      </label>
      <input
        id="repo-url"
        name="repoUrl"
        type="url"
        inputMode="url"
        autoComplete="off"
        spellCheck={false}
        placeholder="https://github.com/owner/repo"
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
        onBlur={onBlur}
        aria-invalid={invalid}
        aria-describedby="repo-url-hint repo-url-error"
        className={cn(
          'h-11 w-full rounded-md border border-input bg-card px-3 font-mono text-sm text-foreground placeholder:text-muted-foreground/70 focus-visible:border-ring focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/25 disabled:opacity-60',
          invalid && 'border-destructive focus-visible:border-destructive focus-visible:ring-destructive/20',
        )}
      />
      <p id="repo-url-hint" className="text-sm text-muted-foreground">
        {'Public repos only — never paste secrets or private code. Try '}
        <button
          type="button"
          disabled={disabled}
          onClick={() => onChange(EXAMPLE_REPO)}
          className="rounded-sm font-mono text-primary underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          {EXAMPLE_REPO.replace('https://', '')}
        </button>
      </p>
      <p id="repo-url-error" className="min-h-5 text-sm text-destructive" aria-live="polite">
        {invalid ? error : ''}
      </p>
    </div>
  )
}
