'use client'

import { useEffect, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import type { GradeInterviewResponse, StartInterviewResponse } from '@/lib/interview/types'
import { cn } from '@/lib/utils'
import { CodeViewer } from './code-viewer'
import { DemoBadge } from './demo-badge'
import { SourceCitation } from './source-citation'

interface ResultsScreenProps {
  session: StartInterviewResponse
  grade: GradeInterviewResponse
  answers: Record<string, string>
  isDemo: boolean
  onTryAgain: () => void
  onChangeLens: () => void
}

export function ResultsScreen({ session, grade, answers, isDemo, onTryAgain, onChangeLens }: ResultsScreenProps) {
  const headingRef = useRef<HTMLHeadingElement>(null)
  const [viewer, setViewer] = useState<{ path: string; line: number } | null>(null)
  const detailById = new Map(grade.details.map((d) => [d.questionId, d]))
  const percent = Math.round(grade.score * 100)
  const missed = session.questions
    .map((question) => ({ question, detail: detailById.get(question.id) }))
    .filter(({ question, detail }) => question.kind !== 'reflection' && detail && !detail.surfaced)

  useEffect(() => {
    headingRef.current?.focus()
  }, [])

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-10 px-4 py-8 sm:px-6 md:py-12">
      <section aria-labelledby="results-heading" className="flex flex-col gap-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="font-mono text-xs uppercase tracking-wide text-muted-foreground">Results</p>
          {isDemo && <DemoBadge label="Demo score · fixture grader" />}
        </div>
        <h1 ref={headingRef} id="results-heading" tabIndex={-1} className="flex flex-col gap-1 outline-none">
          <span className="flex items-baseline gap-3 font-mono tabular-nums">
            <span className="text-7xl font-medium leading-none tracking-tight sm:text-8xl">{grade.surfaced}</span>
            <span className="text-3xl text-muted-foreground sm:text-4xl">/ {grade.asked}</span>
          </span>
          <span className="text-lg font-medium">
            facts surfaced <span className="font-mono text-muted-foreground">· {percent}%</span>
          </span>
        </h1>
        <p className="max-w-2xl text-pretty leading-relaxed text-muted-foreground">
          Grading counts exact facts only. An answer scores when it states the value found on the cited line at commit{' '}
          <code className="font-mono text-sm text-foreground">{session.commit.slice(0, 7)}</code> — writing style,
          length, and model opinion are not part of the score.
          {isDemo && ' In demo mode, a fixture matcher in the browser stands in for the server grader.'}
        </p>
        <div className="flex flex-wrap gap-3">
          <Button size="lg" onClick={onTryAgain}>
            Try again
          </Button>
          <Button size="lg" variant="outline" onClick={onChangeLens}>
            Change lens
          </Button>
          <Button
            size="lg"
            variant="outline"
            onClick={() => setViewer({ path: session.questions[0].path, line: session.questions[0].line })}
          >
            Browse codebase
          </Button>
        </div>
      </section>

      <section aria-labelledby="breakdown-heading" className="flex flex-col gap-4">
        <h2 id="breakdown-heading" className="text-sm font-medium">
          Question breakdown
        </h2>
        <ol className="flex flex-col gap-4">
          {session.questions.map((question, i) => {
            const detail = detailById.get(question.id)
            const answer = answers[question.id]?.trim()
            const status = question.kind === 'reflection' ? 'ungraded' : detail?.surfaced ? 'surfaced' : 'missed'
            return (
              <li key={question.id} className="flex flex-col gap-3 rounded-md border border-border bg-card p-4">
                <div className="flex items-start justify-between gap-3">
                  <h3 className="text-pretty font-medium leading-snug">
                    <span className="mr-2 font-mono text-xs text-muted-foreground">
                      {question.kind === 'reflection' ? 'R' : `Q${i + 1}`}
                    </span>
                    {question.text}
                  </h3>
                  <StatusTag status={status} />
                </div>
                <div className="flex flex-col gap-1">
                  <p className="font-mono text-xs uppercase tracking-wide text-muted-foreground">Your answer</p>
                  <p className={cn('whitespace-pre-wrap text-sm leading-relaxed', !answer && 'italic text-muted-foreground')}>
                    {answer || 'No answer given'}
                  </p>
                </div>
                {detail ? (
                  <div className="flex flex-col gap-1">
                    <p className="font-mono text-xs uppercase tracking-wide text-muted-foreground">Verified fact</p>
                    <SourceCitation
                      path={question.path}
                      line={question.line}
                      citation={detail.citation}
                      commit={session.commit}
                      isDemo={isDemo}
                      revealedFact={detail.fact}
                    />
                  </div>
                ) : (
                  <SourceCitation
                    path={question.path}
                    line={question.line}
                    citation={question.citation}
                    commit={session.commit}
                    isDemo={isDemo}
                    revealedFact="Open-ended — discuss in follow-up, not scored"
                  />
                )}
              </li>
            )
          })}
        </ol>
      </section>

      {missed.length > 0 && (
        <section aria-labelledby="read-next-heading" className="flex flex-col gap-3 rounded-md border border-border bg-card p-5">
          <h2 id="read-next-heading" className="text-sm font-medium">
            Read these lines next
          </h2>
          <ul className="flex flex-col gap-2 text-sm">
            {missed.map(({ question, detail }) => (
              <li key={question.id} className="flex flex-wrap items-baseline justify-between gap-2">
                <button
                  type="button"
                  onClick={() => setViewer({ path: question.path, line: question.line })}
                  className="rounded-sm font-mono text-foreground underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
                >
                  {question.path}:{question.line}
                </button>
                <a
                  href={detail?.citation.url ?? question.citation.url}
                  target="_blank"
                  rel="noreferrer noopener"
                  className="rounded-sm text-primary underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
                >
                  View source ↗
                </a>
              </li>
            ))}
          </ul>
          <p className="text-sm leading-relaxed text-muted-foreground">
            Then try the branch coach in ASI:One:{' '}
            <a
              href="https://asi1.ai/ai/grillmycode"
              target="_blank"
              rel="noreferrer noopener"
              className="rounded-sm font-mono text-primary underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            >
              @grillmycode
            </a>
            .
          </p>
        </section>
      )}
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

function StatusTag({ status }: { status: 'surfaced' | 'missed' | 'ungraded' }) {
  return (
    <span
      className={cn(
        'shrink-0 rounded-sm border px-1.5 py-0.5 font-mono text-[11px] uppercase tracking-wide',
        status === 'surfaced' && 'border-primary bg-primary text-primary-foreground',
        status === 'missed' && 'border-destructive/50 text-destructive',
        status === 'ungraded' && 'border-border bg-muted text-muted-foreground',
      )}
    >
      {status}
    </span>
  )
}
