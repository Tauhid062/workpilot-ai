import { Braces, CircleAlert, MousePointerClick, ShieldCheck, Trash2 } from 'lucide-react'
import { useContext } from 'react'
import { FormField } from '@/components/app/form-field'
import { EmptyState } from '@/components/app/states'
import { Button } from '@/components/ui/button'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { useProjects, useTeamOptions } from '@/features/projects/api'
import { effectiveConfig, KIND_LABEL, needsApproval, placeholders, visibleFields } from '@/features/workflows/graph'
import { useWorkspaceInfo } from '@/features/workspace/api'
import type { ConfigValue, FieldSpec, NodeDef } from '@/types/workflows'
import { BuilderContext } from './builder-context'

const NONE = '__none__'

export function ConfigPanel({ nodeId, type, config, triggerDef, runVariables, onChange, onDelete }: {
  nodeId: string | null
  type?: string
  config?: Record<string, ConfigValue>
  triggerDef?: NodeDef
  runVariables: Record<string, string>
  onChange: (config: Record<string, ConfigValue>) => void
  onDelete: () => void
}) {
  const { defs, issues, readOnly } = useContext(BuilderContext)
  const def = type ? defs.get(type) : undefined
  if (!nodeId || !def || !config) {
    return (
      <EmptyState
        icon={MousePointerClick}
        title="No step selected"
        description={readOnly ? 'Click a step to see how it is set up.' : 'Click a step to set it up, or drag one in from the left.'}
        className="py-10"
      />
    )
  }
  const cfg = effectiveConfig(def, config)
  const mine = issues.get(nodeId) ?? []
  const set = (name: string, value: ConfigValue) => onChange({ ...config, [name]: value })
  const tokens = placeholders(triggerDef, runVariables)

  return (
    <div className="space-y-4">
      <div>
        <p className="text-[11px] font-medium tracking-wide text-muted-foreground uppercase">{KIND_LABEL[def.kind]}</p>
        <h3 className="font-medium">{def.label}</h3>
        <p className="mt-1 text-[13px] text-muted-foreground">{def.description}</p>
      </div>
      {needsApproval(def, config) && (
        <p className="flex gap-2 rounded-md bg-info-soft p-2.5 text-[13px] text-info">
          <ShieldCheck className="mt-0.5 size-4 shrink-0" />
          This step is sensitive. It only runs after someone approves it in a “Wait for approval” step earlier in the workflow.
        </p>
      )}
      {mine.filter((i) => !i.field).map((i) => (
        <p key={i.code} className="flex gap-2 text-[13px] text-destructive"><CircleAlert className="mt-0.5 size-4 shrink-0" />{i.message}</p>
      ))}
      {visibleFields(def, config).length === 0 && <p className="text-[13px] text-muted-foreground">Nothing to set up for this step.</p>}
      {visibleFields(def, config).map((f) => (
        <FieldInput
          key={f.name}
          id={`cfg-${nodeId}-${f.name}`}
          field={f}
          value={cfg[f.name] ?? null}
          error={mine.find((i) => i.field === f.name)?.message}
          disabled={readOnly}
          fieldPaths={triggerDef?.field_paths ?? []}
          tokens={f.templated ? tokens : []}
          onChange={(v) => set(f.name, v)}
        />
      ))}
      {!readOnly && (
        <Button variant="outline" size="sm" className="text-destructive" onClick={onDelete}>
          <Trash2 /> Remove step
        </Button>
      )}
    </div>
  )
}

function FieldInput({ id, field: f, value, error, disabled, fieldPaths, tokens, onChange }: {
  id: string
  field: FieldSpec
  value: ConfigValue
  error?: string
  disabled: boolean
  fieldPaths: string[]
  tokens: { token: string; label: string }[]
  onChange: (v: ConfigValue) => void
}) {
  const { orgId } = useWorkspaceInfo()
  const projects = useProjects(orgId, { page_size: 100, ordering: 'name' })
  const team = useTeamOptions(orgId, f.type === 'user')
  const label = f.required ? f.label : `${f.label} (optional)`
  const insert = tokens.length > 0 && !disabled && (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button type="button" variant="ghost" size="sm" className="h-6 px-1.5 text-xs" aria-label={`Insert a field into ${f.label}`}>
          <Braces className="size-3.5" /> Insert field
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="max-h-72 w-64 overflow-y-auto">
        <DropdownMenuLabel className="text-xs font-normal text-muted-foreground">The value is filled in when the workflow runs.</DropdownMenuLabel>
        {tokens.map((t) => (
          <DropdownMenuItem key={t.token} onSelect={() => onChange(`${value ?? ''}${t.token}`)}>
            <span className="truncate font-mono text-xs">{t.token}</span>
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )

  let control: React.ReactNode
  switch (f.type) {
    case 'textarea':
      control = <Textarea id={id} rows={3} value={String(value ?? '')} maxLength={f.max_length} disabled={disabled} onChange={(e) => onChange(e.target.value)} />
      break
    case 'number':
      control = (
        <Input
          id={id}
          type="number"
          min={f.min}
          max={f.max}
          value={value === null || value === undefined ? '' : String(value)}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value === '' ? null : Number(e.target.value))}
        />
      )
      break
    case 'time':
      control = <Input id={id} type="time" value={String(value ?? '')} disabled={disabled} onChange={(e) => onChange(e.target.value)} />
      break
    case 'select':
    case 'project':
    case 'user':
    case 'field_path': {
      const options =
        f.type === 'select'
          ? f.options ?? []
          : f.type === 'project'
            ? (projects.data?.results ?? []).map((p) => ({ value: p.id, label: `${p.key} · ${p.name}` }))
            : f.type === 'user'
              ? (team.data ?? []).map((m) => ({ value: m.user.id, label: m.user.full_name || m.user.email }))
              : fieldPaths.map((p) => ({ value: p, label: p }))
      const empty = !f.required || f.type !== 'select'
      control = (
        <Select value={value === null || value === '' ? NONE : String(value)} disabled={disabled} onValueChange={(v) => onChange(v === NONE ? '' : v)}>
          <SelectTrigger id={id}><SelectValue /></SelectTrigger>
          <SelectContent>
            {empty && <SelectItem value={NONE}>Not set</SelectItem>}
            {options.map((o) => <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}
          </SelectContent>
        </Select>
      )
      break
    }
    default:
      control = <Input id={id} value={String(value ?? '')} maxLength={f.max_length} disabled={disabled} onChange={(e) => onChange(e.target.value)} />
  }

  return (
    <FormField id={id} label={label} hint={f.help} error={error} labelAction={insert || undefined}>
      {control}
    </FormField>
  )
}
