'use client'

import { useEffect, useRef, useState } from 'react'
import { gradeInterview, startInterview, USE_DEMO_DATA } from '@/lib/interview/adapter'
import { parseGitHubRepoUrl } from '@/lib/interview/github'
import {
  InterviewApiError,
  type GenerationStep,
  type GradeInterviewResponse,
  type Lens,
  type Provider,
  type StartInterviewResponse,
} from '@/lib/interview/types'
import { AppHeader } from './app-header'
import { initialStepStates, type StepState } from './generation-progress'
import { InterviewScreen } from './interview-screen'
import { ResultsScreen } from './results-screen'
import { getProvider } from '@/lib/interview/providers'
import { SessionBar } from './session-bar'
import { SetupScreen } from './setup-screen'

type Phase =
  | { name: 'setup' }
  | { name: 'interview'; session: StartInterviewResponse }
  | { name: 'results'; session: StartInterviewResponse; grade: GradeInterviewResponse }

function toApiError(error: unknown): InterviewApiError {
  if (error instanceof InterviewApiError) return error
  return new InterviewApiError('provider_failure', 'Something went wrong while contacting the interview service.')
}

export function InterviewApp() {
  const [repoUrl, setRepoUrl] = useState('')
  const [lens, setLens] = useState<Lens>('general')
  const [provider, setProvider] = useState<Provider>('nebius')
  const [phase, setPhase] = useState<Phase>({ name: 'setup' })
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [isGenerating, setIsGenerating] = useState(false)
  const [stepStates, setStepStates] = useState<Record<GenerationStep, StepState>>(initialStepStates)
  const [elapsed, setElapsed] = useState(0)
  const [startError, setStartError] = useState<InterviewApiError | null>(null)
  const [isGrading, setIsGrading] = useState(false)
  const [gradeError, setGradeError] = useState<InterviewApiError | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const lensRef = useRef<HTMLFieldSetElement>(null)
  const focusLensOnSetup = useRef(false)

  useEffect(() => () => abortRef.current?.abort(), [])

  useEffect(() => {
    if (!isGenerating) return
    const started = performance.now()
    const timer = setInterval(() => setElapsed((performance.now() - started) / 1000), 100)
    return () => clearInterval(timer)
  }, [isGenerating])

  useEffect(() => {
    window.scrollTo({ top: 0 })
    if (phase.name === 'setup' && focusLensOnSetup.current) {
      focusLensOnSetup.current = false
      lensRef.current?.focus()
    }
  }, [phase.name])

  async function handleStart() {
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    setIsGenerating(true)
    setStartError(null)
    setStepStates(initialStepStates())
    setElapsed(0)

    try {
      const session = await startInterview(
        { repoUrl: repoUrl.trim(), lens, provider, questionCount: 5 },
        {
          signal: controller.signal,
        },
      )
      setAnswers({})
      setGradeError(null)
      setPhase({ name: 'interview', session })
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return
      setStartError(toApiError(error))
    } finally {
      if (abortRef.current === controller) setIsGenerating(false)
    }
  }

  async function handleSubmit(session: StartInterviewResponse) {
    setIsGrading(true)
    setGradeError(null)
    try {
      const grade = await gradeInterview({
        sessionId: session.sessionId,
        answers: session.questions
          .filter((q) => q.kind !== 'reflection')
          .map((q) => ({ questionId: q.id, text: answers[q.id] ?? '' })),
      })
      setPhase({ name: 'results', session, grade })
    } catch (error) {
      setGradeError(toApiError(error))
    } finally {
      setIsGrading(false)
    }
  }

  function goHome() {
    abortRef.current?.abort()
    setIsGenerating(false)
    setStartError(null)
    setPhase({ name: 'setup' })
  }

  function handleChangeLens() {
    focusLensOnSetup.current = true
    setStartError(null)
    setPhase({ name: 'setup' })
  }

  const repo = parseGitHubRepoUrl(repoUrl)
  const repoLabel = repo ? `${repo.owner}/${repo.name}` : repoUrl
  const providerDef = getProvider(provider)

  return (
    <div className="flex min-h-dvh flex-col">
      <AppHeader isDemo={USE_DEMO_DATA} onHome={goHome} />
      {phase.name !== 'setup' && (
        <SessionBar
          repoLabel={repoLabel}
          lens={lens}
          provider={providerDef.title}
          commit={phase.session.commit}
          elapsedSeconds={phase.session.elapsedSeconds}
          modelRun={phase.session.modelRun}
          isDemo={USE_DEMO_DATA}
        />
      )}
      <main className="flex-1">
        {phase.name === 'setup' && (
          <SetupScreen
            repoUrl={repoUrl}
            lens={lens}
            provider={provider}
            isDemo={USE_DEMO_DATA}
            isGenerating={isGenerating}
            stepStates={stepStates}
            elapsed={elapsed}
            error={startError}
            lensRef={lensRef}
            onRepoUrlChange={(value) => {
              setRepoUrl(value)
              setStartError(null)
            }}
            onLensChange={setLens}
            onProviderChange={setProvider}
            onStart={handleStart}
          />
        )}
        {phase.name === 'interview' && (
          <InterviewScreen
            key={phase.session.sessionId}
            session={phase.session}
            answers={answers}
            isDemo={USE_DEMO_DATA}
            isGrading={isGrading}
            gradeError={gradeError}
            onBackToSetup={goHome}
            onAnswerChange={(id, text) => setAnswers((prev) => ({ ...prev, [id]: text }))}
            onSubmit={() => handleSubmit(phase.session)}
          />
        )}
        {phase.name === 'results' && (
          <ResultsScreen
            session={phase.session}
            grade={phase.grade}
            answers={answers}
            isDemo={USE_DEMO_DATA}
            onTryAgain={() => {
              setPhase({ name: 'setup' })
              handleStart()
            }}
            onChangeLens={handleChangeLens}
          />
        )}
      </main>
      <footer className="border-t border-border">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-2 px-4 py-3 font-mono text-xs text-muted-foreground sm:px-6">
          <span>Grill Me on My Code</span>
          <span className="flex gap-4">
            <a
              className="rounded-sm underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
              href="https://github.com/pramodh-bn/grill-my-code"
              target="_blank"
              rel="noreferrer noopener"
            >
              source
            </a>
            <a
              className="rounded-sm underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
              href="https://asi1.ai/ai/grillmycode"
              target="_blank"
              rel="noreferrer noopener"
            >
              @grillmycode
            </a>
          </span>
        </div>
      </footer>
    </div>
  )
}
