import { FlaskConical, Info, Sparkles } from 'lucide-react'
import type { ReactNode } from 'react'
import { Badge } from '@/components/ui/badge'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { useAIStatus } from '@/features/ai/api'
import { engineLabel } from '@/features/ai/labels'
import { cn } from '@/lib/utils'

/** Says which engine wrote a result. Demo results are labelled as such, always. */
export function EngineBadge({ meta, className }: { meta: { is_demo: boolean; model_name: string }; className?: string }) {
  if (meta.is_demo)
    return (
      <Tooltip>
        <TooltipTrigger asChild>
          <span className={cn('inline-flex', className)}>
            <Badge variant="warning"><FlaskConical className="size-3" /> Demo mode</Badge>
          </span>
        </TooltipTrigger>
        <TooltipContent>Written by built-in rules, not an AI model. Set an Anthropic API key for real analysis.</TooltipContent>
      </Tooltip>
    )
  return <Badge variant="info" className={className}><Sparkles className="size-3" /> {engineLabel(meta)}</Badge>
}

/** A banner shown on AI pages while no API key is configured. */
export function DemoModeNotice({ orgId }: { orgId: string }) {
  const status = useAIStatus(orgId)
  if (!status.data?.demo) return null
  return (
    <div role="note" className="mb-5 flex items-start gap-3 rounded-lg border border-warning/30 bg-warning-soft px-4 py-3 text-sm">
      <FlaskConical className="mt-0.5 size-4 shrink-0 text-warning" />
      <p>
        <span className="font-medium">Demo mode.</span> No Anthropic API key is set, so results come from built-in rules
        and your own workspace data, not from an AI model. They're labelled "Demo mode" everywhere they appear.
      </p>
    </div>
  )
}

/** Marks a number or date as an AI estimate, never a promise. */
export function Estimate({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span className={cn('inline-flex items-center gap-1', className)}>
      {children}
      <span className="rounded bg-muted px-1 text-[10px] font-medium uppercase tracking-wide text-muted-foreground">est.</span>
    </span>
  )
}

export function EstimateNote({ children }: { children: ReactNode }) {
  return (
    <p className="flex items-start gap-2 rounded-md bg-muted/60 px-3 py-2 text-xs text-muted-foreground">
      <Info className="mt-0.5 size-3.5 shrink-0" />
      <span>{children}</span>
    </p>
  )
}
