'use client'

import { forwardRef } from 'react'
import { PROVIDERS } from '@/lib/interview/providers'
import type { Provider } from '@/lib/interview/types'
import { cn } from '@/lib/utils'

interface ProviderPickerProps {
  value: Provider
  disabled?: boolean
  onChange: (provider: Provider) => void
}

export const ProviderPicker = forwardRef<HTMLFieldSetElement, ProviderPickerProps>(function ProviderPicker(
  { value, disabled, onChange },
  ref,
) {
  return (
    <fieldset ref={ref} tabIndex={-1} disabled={disabled} className="flex flex-col gap-3 outline-none">
      <legend className="mb-3 flex w-full flex-wrap items-baseline justify-between gap-2 text-sm font-medium">
        Demo provider
        <span className="text-xs font-normal text-muted-foreground">
          Shipmas uses Nebius; Nexus uses Fireworks.
        </span>
      </legend>
      <div className="grid gap-2 sm:grid-cols-2">
        {PROVIDERS.map((provider) => {
          const selected = provider.id === value
          return (
            <label
              key={provider.id}
              className={cn(
                'relative flex cursor-pointer flex-col gap-1.5 rounded-md border bg-card p-3 transition-colors has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/30 has-[:disabled]:cursor-not-allowed',
                selected ? 'border-primary bg-accent/50' : 'border-border hover:border-foreground/30',
              )}
            >
              <input
                type="radio"
                disabled={disabled}
                name="provider"
                value={provider.id}
                checked={selected}
                onChange={() => onChange(provider.id)}
                className="sr-only"
              />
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
                {provider.title}
              </span>
              <span className="text-pretty text-sm leading-relaxed text-muted-foreground">{provider.summary}</span>
            </label>
          )
        })}
      </div>
    </fieldset>
  )
})
