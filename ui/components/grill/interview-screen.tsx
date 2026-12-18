'use client'

import { type KeyboardEvent, useEffect, useRef, useState } from 'react'
import { Loader2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import type { InterviewApiError, StartInterviewResponse } from '@/lib/interview/types'
import { cn } from '@/lib/utils'
import { ErrorPanel } from './error-panel'
import { CodeViewer } from './code-viewer'
import { SandboxPanel } from './sandbox-panel'
import { SourceCitation } from './source-citation'

interface InterviewScreenProps {
  session: StartInterviewResponse
  answers: Record<string, string>
  isDemo: boolean
  isGrading: boolean
  gradeError: InterviewApiError | null
  onBackToSetup: () => void
  onAnswerChange: (questionId: string, text: string) => void
  onSubmit: () => void
}

export function InterviewScreen({
  session,
  answers,
  isDemo,
  isGrading,
  gradeError,
  onBackToSetup,
  onAnswerChange,
  onSubmit,
}: InterviewScreenProps) {
  const [index, setIndex] = useState(0)
  const [viewer, setViewer] = useState<{ path: string; line: number } | null>(null)
  const headingRef = useRef<HTMLHeadingElement>(null)
  const firstRender = useRef(true)
  const total = session.questions.length
  const question = session.questions[index]
  const isLast = index === total - 1
  const isReflection = question.kind === 'reflection'
  const unanswered = session.questions.filter((q) => q.kind !== 'reflection' && !answers[q.id]?.trim()).length

  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false
      return
    }
    headingRef.current?.focus()
  }, [index])

  function handleAnswerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) {
      event.preventDefault()
      if (isLast) onSubmit()
      else setIndex((i) => i + 1)
    }
  }

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-8 sm:px-6 md:py-12">
      {session.partialScan && (
        <p role="status" className="rounded-md border border-foreground/25 bg-highlight/60 px-4 py-3 text-sm leading-relaxed">
          <span className="font-medium">Partial scan.</span>{' '}
          This repository exceeded the scanner’s file limit, so questions come from the files that were read. Facts
          are still line-verified.
        </p>
      )}

      <nav aria-label="Interview progress" className="flex flex-col gap-2">
        <div className="flex items-baseline justify-between font-mono text-xs text-muted-foreground">
          <span>
            <span className="text-foreground tabular-nums">
              {index + 1}/{total}
            </span>{' '}
            questions
          </span>
          {isReflection && <span>ungraded</span>}
        </div>
        <ol className="flex gap-1">
          {session.questions.map((q, i) => (
            <li key={q.id} className="flex-1">
              <button
                type="button"
                onClick={() => setIndex(i)}
                aria-current={i === index ? 'step' : undefined}
                aria-label={`Go to ${q.kind === 'reflection' ? 'reflection' : `question ${i + 1}`}${answers[q.id]?.trim() ? ', answered' : ''}`}
                className={cn(
                  'block h-1.5 w-full rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring',
                  i === index ? 'bg-primary' : answers[q.id]?.trim() ? 'bg-foreground/40' : 'bg-border',
                  q.kind === 'reflection' && i !== index && 'opacity-50',
                )}
              />
            </li>
          ))}
        </ol>
      </nav>

      <section aria-labelledby="question-heading" className="flex flex-col gap-5">
        <div className="flex flex-col gap-2">
          <p className="font-mono text-xs uppercase tracking-wide text-muted-foreground">
            {isReflection ? 'Design reflection · not scored' : `Question ${index + 1}`}
          </p>
          <h1
            id="question-heading"
            ref={headingRef}
            tabIndex={-1}
            className="text-pretty text-2xl font-semibold leading-snug tracking-tight outline-none sm:text-3xl"
          >
            {question.text}
          </h1>
        </div>

        <SourceCitation
          path={question.path}
          line={question.line}
          citation={question.citation}
          commit={session.commit}
          isDemo={isDemo}
        />

        <div className="flex flex-wrap items-center gap-3">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => setViewer({ path: question.path, line: question.line })}
          >
            Browse scanned code
          </Button>
          <span className="text-xs text-muted-foreground">
            Opens the pinned snapshot in the viewer with the cited line highlighted.
          </span>
        </div>

        {isReflection && (
          <p className="text-sm leading-relaxed text-muted-foreground">
            A design tradeoff can’t be scored from one literal source line. Use this to rehearse the follow-up
            conversation — it does not affect your score.
          </p>
        )}

        <div className="flex flex-col gap-2">
          <label htmlFor={`answer-${question.id}`} className="text-sm font-medium">
            Your answer
          </label>
          <textarea
            key={question.id}
            id={`answer-${question.id}`}
            rows={isReflection ? 7 : 4}
            value={answers[question.id] ?? ''}
            onChange={(event) => onAnswerChange(question.id, event.target.value)}
            onKeyDown={handleAnswerKeyDown}
            disabled={isGrading}
            placeholder={isReflection ? 'Talk it through…' : 'State the value and where it applies.'}
            aria-describedby="answer-hint"
            className="w-full resize-y rounded-md border border-input bg-card px-3 py-2.5 text-base leading-relaxed placeholder:text-muted-foreground/70 focus-visible:border-ring focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/25 disabled:opacity-60"
          />
          <p id="answer-hint" className="text-xs text-muted-foreground">
            Answer from memory. ⌘/Ctrl + Enter to continue. Don’t paste secrets or private code.
          </p>
        </div>
      </section>

      <SandboxPanel sessionId={session.sessionId} />

      {gradeError && <ErrorPanel error={gradeError} onRetry={onSubmit} />}

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-5">
        <Button
          variant="outline"
          size="lg"
          onClick={() => (index === 0 ? onBackToSetup() : setIndex((i) => i - 1))}
          disabled={isGrading}
        >
          {index === 0 ? 'Back to setup' : 'Back'}
        </Button>
        <div className="flex flex-wrap items-center gap-3">
          {isLast && unanswered > 0 && (
            <span className="text-sm text-muted-foreground">
              {unanswered} graded {unanswered === 1 ? 'question' : 'questions'} blank
            </span>
          )}
          {isLast ? (
            <Button size="lg" onClick={onSubmit} disabled={isGrading}>
              {isGrading ? (
                <>
                  <Loader2 className="animate-spin" aria-hidden="true" />
                  Grading…
                </>
              ) : (
                'Submit interview'
              )}
            </Button>
          ) : (
            <Button size="lg" onClick={() => setIndex((i) => i + 1)}>
              Next
            </Button>
          )}
        </div>
      </div>
      <p className="sr-only" aria-live="polite">
        {isGrading ? 'Grading your answers.' : ''}
      </p>
      {viewer && (
        <CodeViewer
          sessionId={session.sessionId}
          commit={session.commit}
          initialPath={viewer.path}
          initialLine={viewer.line}
          onClose={() => setViewer(null)}
        />
      )}
    </div>
  )
}
