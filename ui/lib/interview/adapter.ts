"use client"

import {
  InterviewApiError,
  type GradeInterviewRequest,
  type GradeInterviewResponse,
  type SandboxResult,
  type SnapshotFile,
  type SnapshotFileContent,
  type StartInterviewRequest,
  type StartInterviewResponse,
} from './types'

// All browser requests go through the same-origin Next proxy; no API key is shipped.
export const USE_DEMO_DATA = false

async function readJsonOrThrow<T>(response: Response): Promise<T> {
  if (response.ok) return (await response.json()) as T
  const body = (await response.json().catch(() => null)) as {
    code?: InterviewApiError['code']
    message?: string
    retryAfterSeconds?: number
  } | null
  throw new InterviewApiError(
    body?.code ?? 'provider_failure',
    body?.message ?? `Request failed with status ${response.status}.`,
    body?.retryAfterSeconds,
  )
}

export async function startInterview(request: StartInterviewRequest, options: { signal?: AbortSignal } = {}): Promise<StartInterviewResponse> {
  const response = await fetch('/api/interviews', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
    signal: options.signal,
  })
  return readJsonOrThrow<StartInterviewResponse>(response)
}

export async function gradeInterview(request: GradeInterviewRequest, options: { signal?: AbortSignal } = {}): Promise<GradeInterviewResponse> {
  const response = await fetch(`/api/interviews/${encodeURIComponent(request.sessionId)}/grade`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ answers: request.answers }),
    signal: options.signal,
  })
  return readJsonOrThrow<GradeInterviewResponse>(response)
}

export async function runSandbox(sessionId: string): Promise<SandboxResult> {
  const response = await fetch(`/api/interviews/${encodeURIComponent(sessionId)}/sandbox`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: '{}',
  })
  return readJsonOrThrow<SandboxResult>(response)
}

export async function listFiles(sessionId: string): Promise<{ commit: string; files: SnapshotFile[] }> {
  const response = await fetch(`/api/interviews/${encodeURIComponent(sessionId)}/files`)
  return readJsonOrThrow<{ commit: string; files: SnapshotFile[] }>(response)
}

export async function readFile(sessionId: string, path: string): Promise<SnapshotFileContent> {
  const response = await fetch(
    `/api/interviews/${encodeURIComponent(sessionId)}/file?path=${encodeURIComponent(path)}`,
  )
  return readJsonOrThrow<SnapshotFileContent>(response)
}
