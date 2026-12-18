import { Handle, Position, type Node, type NodeProps } from '@xyflow/react'
import { CircleAlert, ShieldCheck, TriangleAlert } from 'lucide-react'
import { useContext } from 'react'
import { HANDLE_LABEL, KIND_LABEL, needsApproval } from '@/features/workflows/graph'
import { cn } from '@/lib/utils'
import type { ConfigValue, NodeDef } from '@/types/workflows'
import { BuilderContext } from './builder-context'
import { NodeIcon } from './node-icon'

export interface StepData extends Record<string, unknown> {
  type: string
  config: Record<string, ConfigValue>
}
export type StepNodeType = Node<StepData, 'step'>

const KIND_STYLE: Record<string, string> = {
  trigger: 'border-t-primary',
  condition: 'border-t-warning',
  control: 'border-t-info',
  action: 'border-t-success',
}

const ICON_STYLE: Record<string, string> = {
  trigger: 'bg-primary-soft text-primary-soft-foreground',
  condition: 'bg-warning-soft text-warning',
  control: 'bg-info-soft text-info',
  action: 'bg-success-soft text-success',
}

export function StepNode({ id, data, selected }: NodeProps<StepNodeType>) {
  const { defs, issues } = useContext(BuilderContext)
  const def = defs.get(data.type)
  const mine = issues.get(id) ?? []
  const hasError = mine.some((i) => i.level === 'error')
  const kind = def?.kind ?? 'action'
  const outputs = def?.outputs ?? ['next']

  return (
    <div
      data-testid={`step-${id}`}
      className={cn(
        'w-60 rounded-lg border border-t-4 bg-card text-left shadow-sm',
        KIND_STYLE[kind],
        selected && 'ring-2 ring-ring/50',
        hasError && 'border-destructive/60',
      )}
    >
      {kind !== 'trigger' && <Handle type="target" position={Position.Top} className="size-2.5! bg-muted-foreground!" />}
      <div className="flex items-start gap-2.5 p-3">
        <span className={cn('grid size-8 shrink-0 place-items-center rounded-md', ICON_STYLE[kind])}>
          <NodeIcon name={def?.icon ?? ''} className="size-4" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-medium tracking-wide text-muted-foreground uppercase">{KIND_LABEL[kind]}</p>
          <p className="truncate text-[13px] font-medium">{def?.label ?? 'Unknown step'}</p>
          {summary(def, data.config) && <p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground">{summary(def, data.config)}</p>}
        </div>
      </div>
      {(mine.length > 0 || needsApproval(def, data.config)) && (
        <div className="space-y-1 border-t px-3 py-2 text-xs">
          {needsApproval(def, data.config) && (
            <p className="flex items-center gap-1 text-info"><ShieldCheck className="size-3.5" /> Runs only after approval</p>
          )}
          {mine.map((i) => (
            <p key={i.code + (i.field ?? '')} className={cn('flex items-start gap-1', i.level === 'error' ? 'text-destructive' : 'text-warning')}>
              {i.level === 'error' ? <CircleAlert className="mt-px size-3.5 shrink-0" /> : <TriangleAlert className="mt-px size-3.5 shrink-0" />}
              {i.message}
            </p>
          ))}
        </div>
      )}
      {outputs.length === 1 ? (
        <Handle type="source" id={outputs[0]} position={Position.Bottom} className="size-2.5! bg-muted-foreground!" />
      ) : (
        outputs.map((h, idx) => (
          <Handle
            key={h}
            type="source"
            id={h}
            position={Position.Bottom}
            style={{ left: `${((idx + 1) / (outputs.length + 1)) * 100}%` }}
            className={cn('size-3!', h === 'true' ? 'bg-success!' : 'bg-destructive!')}
          >
            <span className="pointer-events-none absolute top-2 left-1/2 -translate-x-1/2 text-[10px] font-medium text-muted-foreground">{HANDLE_LABEL[h] ?? h}</span>
          </Handle>
        ))
      )}
    </div>
  )
}

/** One line on what the step is set to do, from its select answers. */
function summary(def: NodeDef | undefined, config: Record<string, ConfigValue>) {
  if (!def) return ''
  const parts: string[] = []
  for (const f of def.fields) {
    const v = config[f.name] ?? f.default
    if (v === undefined || v === null || v === '') continue
    if (f.type === 'select') parts.push(f.options?.find((o) => o.value === String(v))?.label ?? String(v))
    else if (f.type === 'text' && f.name === 'title') parts.push(String(v))
    if (parts.length === 2) break
  }
  return parts.join(' · ')
}
