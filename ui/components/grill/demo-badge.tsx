import { cn } from '@/lib/utils'

export function DemoBadge({ className, label = 'Demo data' }: { className?: string; label?: string }) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-sm border border-dashed border-foreground/40 bg-highlight px-1.5 py-0.5 font-mono text-[11px] font-medium uppercase tracking-wide text-foreground',
        className,
      )}
    >
      <span aria-hidden="true" className="size-1.5 rounded-full bg-foreground" />
      {label}
    </span>
  )
}
