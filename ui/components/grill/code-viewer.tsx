'use client'

import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { listFiles, readFile } from '@/lib/interview/adapter'
import type { SnapshotFile, SnapshotFileContent } from '@/lib/interview/types'
import { cn } from '@/lib/utils'

interface CodeViewerProps {
  sessionId: string
  commit: string
  initialPath: string
  initialLine?: number
  onClose: () => void
}

export function CodeViewer({ sessionId, commit, initialPath, initialLine, onClose }: CodeViewerProps) {
  const [files, setFiles] = useState<SnapshotFile[]>([])
  const [path, setPath] = useState(initialPath)
  const [file, setFile] = useState<SnapshotFileContent | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const targetRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let cancelled = false
    listFiles(sessionId)
      .then((result) => {
        if (!cancelled) setFiles(result.files)
      })
      .catch((cause) => {
        if (!cancelled) setError(cause instanceof Error ? cause.message : 'Could not load the snapshot.')
      })
    return () => {
      cancelled = true
    }
  }, [sessionId])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    readFile(sessionId, path)
      .then((result) => {
        if (!cancelled) {
          setFile(result)
          setLoading(false)
        }
      })
      .catch((cause) => {
        if (!cancelled) {
          setError(cause instanceof Error ? cause.message : 'Could not load the file.')
          setLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [sessionId, path])

  useEffect(() => {
    if (file && path === initialPath) targetRef.current?.scrollIntoView({ block: 'center' })
  }, [file, path, initialPath])

  useEffect(() => {
    function onKey(event: globalThis.KeyboardEvent) {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const lines = file?.content.split('\n') ?? []

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 p-3 sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-label="Codebase viewer"
    >
      <div className="flex h-[85vh] w-full max-w-5xl flex-col overflow-hidden rounded-lg border border-border bg-card shadow-xl">
        <header className="flex items-center justify-between gap-3 border-b border-border px-4 py-2.5">
          <div className="min-w-0 truncate font-mono text-xs text-muted-foreground">
            <span className="text-foreground">{path}</span> @ {commit.slice(0, 7)} · scanned snapshot
          </div>
          <Button variant="ghost" size="icon-sm" onClick={onClose} aria-label="Close codebase viewer">
            <X />
          </Button>
        </header>
        <div className="flex min-h-0 flex-1">
          <nav aria-label="Scanned files" className="hidden w-60 shrink-0 flex-col gap-0.5 overflow-auto border-r border-border p-2 sm:flex">
            {files.map((entry) => (
              <button
                key={entry.path}
                type="button"
                onClick={() => setPath(entry.path)}
                className={cn(
                  'flex items-center justify-between gap-2 rounded-sm px-2 py-1.5 text-left font-mono text-xs transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring',
                  entry.path === path ? 'bg-accent text-foreground' : 'text-muted-foreground hover:bg-muted',
                )}
              >
                <span className="truncate">{entry.path}</span>
                {entry.citedLines.length > 0 && (
                  <span className="size-1.5 shrink-0 rounded-full bg-primary" aria-label="has cited lines" />
                )}
              </button>
            ))}
          </nav>
          <div className="min-w-0 flex-1 overflow-auto bg-background p-3 font-mono text-xs leading-relaxed">
            {loading && <p className="text-muted-foreground">Loading…</p>}
            {error && (
              <p className="text-destructive" role="alert">
                {error}
              </p>
            )}
            {file && !loading && (
              <div>
                {lines.map((text, index) => {
                  const number = index + 1
                  const cited = file.citedLines.includes(number)
                  const focused = number === initialLine && path === initialPath
                  return (
                    <div
                      key={number}
                      ref={focused ? targetRef : undefined}
                      className={cn(
                        'flex gap-3 whitespace-pre',
                        cited && 'bg-highlight/70',
                        focused && 'ring-1 ring-primary/40',
                      )}
                    >
                      <span className="w-10 shrink-0 select-none text-right text-gutter tabular-nums">{number}</span>
                      <span className="min-w-0 flex-1 whitespace-pre-wrap break-words">{text || ' '}</span>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
