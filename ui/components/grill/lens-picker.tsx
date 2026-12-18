'use client'

import { forwardRef } from 'react'
import { LENSES } from '@/lib/interview/lenses'
import type { Lens } from '@/lib/interview/types'
import { cn } from '@/lib/utils'

interface LensPickerProps {
  value: Lens
  disabled?: boolean
  isDemo?: boolean
  onChange: (lens: Lens) => void
}

export const LensPicker = forwardRef<HTMLFieldSetElement, LensPickerProps>(function LensPicker(
  { value, disabled, isDemo = false, onChange },
  ref,
) {
  return (
    <fieldset ref={ref} tabIndex={-1} disabled={disabled} className="flex flex-col gap-3 outline-none">
      <legend className="mb-3 flex w-full flex-wrap items-baseline justify-between gap-2 text-sm font-medium">
        Interview lens
        <span className="text-xs font-normal text-muted-foreground">
          Each lens changes which verified facts are prioritized.
        </span>
      </legend>
      <div className="grid gap-2 sm:grid-cols-2">
        {LENSES.map((lens) => {
          const selected = lens.id === value
          return (
            <label
              key={lens.id}
              className={cn(
                'relative flex cursor-pointer flex-col gap-1.5 rounded-md border bg-card p-3 transition-colors has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/30 has-[:disabled]:cursor-not-allowed',
                selected ? 'border-primary bg-accent/50' : 'border-border hover:border-foreground/30',
                lens.id === 'system-design' && 'sm:col-span-2',
              )}
            >
              <input
                type="radio"
                disabled={!isDemo && !lens.matchesCli}
                name="lens"
                value={lens.id}
                checked={selected}
                onChange={() => onChange(lens.id)}
                className="sr-only"
              />
              <span className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2 font-medium">
                  <span
                    aria-hidden="true"
                    className={cn(
                      'flex size-3.5 items-center justify-center rounded-full border',
                      selected ? 'border-primary' : 'border-input',
                    )}
                  >
                    {selected && <span className="size-1.5 rounded-full bg-primary" />}
                  </span>
                  {lens.title}
                </span>
              </span>
              <span className="text-pretty text-sm leading-relaxed text-muted-foreground">{lens.summary}</span>
            </label>
          )
        })}
      </div>
    </fieldset>
  )
})
