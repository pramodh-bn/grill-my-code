/**
 * Proposed browser ↔ server contract for Grill Me on My Code.
 *
 * The Python prototype currently runs as a CLI with no HTTP API. These types
 * describe the boundary it should expose. The browser must never receive
 * expected fact values or scoring keys — only question text and citations.
 */

export type Lens = 'general' | 'backend' | 'frontend' | 'security' | 'system-design'

export type Provider = 'nebius' | 'fireworks'

export interface StartInterviewRequest {
  repoUrl: string
  lens: Lens
  provider: Provider
  questionCount: 5
}

export interface Citation {
  /** Display label, e.g. "src/http/client.py:42" */
  label: string
  /** Permalink to the pinned commit, e.g. https://github.com/o/r/blob/<sha>/path#L42 */
  url: string
}

export interface InterviewQuestion {
  id: string
  text: string
  citation: Citation
  path: string
  line: number
  /**
   * Optional extension: "reflection" items are open-ended design prompts.
   * They are never scored. Omitted or "fact" means a line-verified question.
   */
  kind?: 'fact' | 'reflection'
}

export interface StartInterviewResponse {
  sessionId: string
  /** Full commit SHA the questions are pinned to. */
  commit: string
  elapsedSeconds: number
  provider: Provider
  /** Present only for Nebius calls with a real model ID and positive token usage. */
  modelRun?: { provider: string; model: string; latencyMs: number; completionTokens: number }
  /** True when the server hit a file/size limit and scanned only part of the repo. */
  partialScan: boolean
  questions: InterviewQuestion[]
}

export interface AnswerInput {
  questionId: string
  text: string
}

export interface GradeInterviewRequest {
  sessionId: string
  answers: AnswerInput[]
}

export interface GradeDetail {
  questionId: string
  surfaced: boolean
  /** The verified fact, revealed only after grading. */
  fact: string
  citation: Citation
}

export interface GradeInterviewResponse {
  surfaced: number
  asked: number
  /** Ratio computed by the server, 0–1. The browser does not recompute it. */
  score: number
  details: GradeDetail[]
}

export interface SandboxResult {
  ran: boolean
  reason?: string
  command?: string
  exitCode?: number | null
  ok?: boolean
  timedOut?: boolean
  durationSeconds?: number
  stdout?: string
  stderr?: string
}

export interface SnapshotFile {
  path: string
  lines: number
  citedLines: number[]
}

export interface SnapshotFileContent {
  path: string
  commit: string
  content: string
  citedLines: number[]
}

export type GenerationStep = 'fetch' | 'scan' | 'select' | 'verify'

export interface ProgressEvent {
  step: GenerationStep
  status: 'active' | 'done'
}

export type InterviewErrorCode =
  | 'invalid_repo'
  | 'rate_limited'
  | 'no_supported_files'
  | 'insufficient_facts'
  | 'provider_failure'
  | 'session_expired'

export class InterviewApiError extends Error {
  constructor(
    public readonly code: InterviewErrorCode,
    message: string,
    public readonly retryAfterSeconds?: number,
  ) {
    super(message)
    this.name = 'InterviewApiError'
  }
}
