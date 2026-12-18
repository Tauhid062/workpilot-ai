import '@xyflow/react/dist/style.css'
import {
  addEdge,
  Background,
  Controls,
  EdgeChangeset,
  MarkerType,
  NodeChangeset,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type Connection,
  type Edge,
} from '@xyflow/react'
import { ArrowLeft, CircleAlert, FlaskConical, Power, PowerOff, Save } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router'
import { toast } from 'sonner'
import { ErrorState } from '@/components/app/states'
import { ConfigPanel } from '@/components/workflows/config-panel'
import { RunResult, RunsPanel } from '@/components/workflows/run-views'
import { BuilderContext } from '@/components/workflows/builder-context'
import { NodeIcon } from '@/components/workflows/node-icon'
import { StepNode, type StepNodeType } from '@/components/workflows/step-node'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { useDebounced } from '@/hooks/use-debounced'
import {
  useRegistry,
  useSaveWorkflow,
  useTestRecords,
  useTestWorkflow,
  useValidateGraph,
  useWorkflow,
  useWorkflowAction,
} from '@/features/workflows/api'
import { connectionProblem, edgeId, HANDLE_LABEL, issuesByNode, KIND_LABEL, KIND_ORDER, newNode, signature } from '@/features/workflows/graph'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { errorMessage } from '@/lib/errors'
import { cn } from '@/lib/utils'
import type { ExecutionDetail, Graph, Issue, NodeDef, Registry, WorkflowDetail } from '@/types/workflows'

const DRAG_TYPE = 'application/x-workpilot-step'
const NODE_TYPES = { step: StepNode }

export function WorkflowBuilderPage() {
  const { workflowId } = useParams()
  const { orgId } = useWorkspaceInfo()
  const wf = useWorkflow(orgId, workflowId)
  const registry = useRegistry(orgId)

  if (wf.isLoading || registry.isLoading) return <Skeleton className="h-[70vh]" />
  if (wf.isError || registry.isError) {
    return <ErrorState message={errorMessage(wf.error ?? registry.error)} onRetry={() => { wf.refetch(); registry.refetch() }} />
  }
  return (
    <ReactFlowProvider>
      {/* Re-mount when another workflow opens, so the canvas starts from what the server has. */}
      <Builder key={wf.data!.id} workflow={wf.data!} registry={registry.data!} />
    </ReactFlowProvider>
  )
}

function toNodes(graph: Graph): StepNodeType[] {
  return graph.nodes.map((n) => ({ id: n.id, type: 'step', position: n.position, data: { type: n.type, config: n.config ?? {} } }))
}

function toEdges(graph: Graph): Edge[] {
  return graph.edges.map((e) => decorate({ id: e.id || edgeId(e.source, e.sourceHandle || 'next', e.target), source: e.source, target: e.target, sourceHandle: e.sourceHandle || 'next' }))
}

function decorate(e: Edge): Edge {
  const label = HANDLE_LABEL[e.sourceHandle ?? 'next']
  return { ...e, type: 'smoothstep', label: label || undefined, markerEnd: { type: MarkerType.ArrowClosed } }
}

function toGraph(nodes: StepNodeType[], edges: Edge[]): Graph {
  return {
    nodes: nodes.map((n) => ({ id: n.id, type: n.data.type, config: n.data.config, position: { x: Math.round(n.position.x), y: Math.round(n.position.y) } })),
    edges: edges.map((e) => ({ id: e.id, source: e.source, target: e.target, sourceHandle: e.sourceHandle ?? 'next' })),
  }
}

function Builder({ workflow, registry }: { workflow: WorkflowDetail; registry: Registry }) {
  const { orgId, can } = useWorkspaceInfo()
  const readOnly = !can('workflows.manage')
  const flow = useReactFlow()
  const defs = useMemo(() => new Map(registry.nodes.map((d) => [d.type, d])), [registry])
  const [nodes, setNodes] = useState<StepNodeType[]>(() => toNodes(workflow.graph))
  const [edges, setEdges] = useState<Edge[]>(() => toEdges(workflow.graph))
  const [name, setName] = useState(workflow.name)
  const [issues, setIssues] = useState<Issue[]>(workflow.issues)
  const [testing, setTesting] = useState(false)
  const save = useSaveWorkflow(orgId, workflow.id)
  const activate = useWorkflowAction(orgId, 'activate')
  const deactivate = useWorkflowAction(orgId, 'deactivate')
  const validate = useValidateGraph(orgId)

  const graph = useMemo(() => toGraph(nodes, edges), [nodes, edges])
  const sig = signature(graph)
  const [savedSig, setSavedSig] = useState(() => signature(workflow.graph))
  const dirty = sig !== savedSig || name.trim() !== workflow.name
  const errors = issues.filter((i) => i.level === 'error')
  const selected = nodes.find((n) => n.selected)
  const triggerNode = nodes.find((n) => defs.get(n.data.type)?.kind === 'trigger')
  const triggerDef = triggerNode ? defs.get(triggerNode.data.type) : undefined

  // Ask the server what's wrong as the graph changes; it's the same check that guards saving and running.
  const graphRef = useRef(graph)
  useEffect(() => { graphRef.current = graph })
  const debouncedSig = useDebounced(sig, 500)
  const check = validate.mutateAsync
  useEffect(() => {
    if (debouncedSig === savedSig) return
    let live = true
    check(graphRef.current).then((r) => live && setIssues(r.issues), () => {})
    return () => { live = false }
  }, [debouncedSig, savedSig, check])

  const onNodesChange = useCallback(
    (changes: NodeChangeset<StepNodeType>) => {
      const allowed = readOnly ? new NodeChangeset<StepNodeType>(changes.toArray().filter((c) => c.type === 'select' || c.type === 'dimensions')) : changes
      setNodes((ns) => allowed.applyTo(ns))
    },
    [readOnly],
  )
  const onEdgesChange = useCallback(
    (changes: EdgeChangeset) => {
      const allowed = readOnly ? new EdgeChangeset(changes.toArray().filter((c) => c.type === 'select')) : changes
      setEdges((es) => allowed.applyTo(es))
    },
    [readOnly],
  )
  const onConnect = useCallback(
    (c: Connection) => {
      const handle = c.sourceHandle ?? 'next'
      const problem = connectionProblem(graph, defs, c.source, c.target, handle)
      if (problem) return void toast.error(problem)
      setEdges((es) => addEdge(decorate({ ...c, id: edgeId(c.source, handle, c.target), sourceHandle: handle }), es))
    },
    [graph, defs],
  )

  const addStep = (def: NodeDef, position?: { x: number; y: number }) => {
    if (!def.available) return
    if (def.kind === 'trigger' && triggerNode) return void toast.error('A workflow has one trigger. Remove the current one first.')
    if (nodes.length >= registry.limits.nodes) return void toast.error(`A workflow can have up to ${registry.limits.nodes} steps.`)
    const lowest = nodes.reduce((y, n) => Math.max(y, n.position.y), -140)
    const node = newNode(def, nodes.map((n) => n.id), position ?? { x: 0, y: lowest + 140 })
    setNodes((ns) => [...ns.map((n) => ({ ...n, selected: false })), { id: node.id, type: 'step', position: node.position, data: { type: node.type, config: node.config }, selected: true }])
  }

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault()
    const def = defs.get(e.dataTransfer.getData(DRAG_TYPE))
    if (def) addStep(def, flow.screenToFlowPosition({ x: e.clientX - 120, y: e.clientY - 30 }))
  }

  const updateConfig = (id: string, config: Record<string, string | number | null>) =>
    setNodes((ns) => ns.map((n) => (n.id === id ? { ...n, data: { ...n.data, config } } : n)))
  const removeStep = (id: string) => {
    setNodes((ns) => ns.filter((n) => n.id !== id))
    setEdges((es) => es.filter((e) => e.source !== id && e.target !== id))
  }

  const persist = async () => {
    const saved = await save.mutateAsync({ name: name.trim() || workflow.name, graph })
    setSavedSig(signature(saved.graph))
    setIssues(saved.issues)
    return saved
  }
  const onSave = () => persist().then(() => toast.success('Workflow saved'), (e) => toast.error(errorMessage(e)))
  const onToggle = async () => {
    try {
      if (workflow.is_active) {
        await deactivate.mutateAsync(workflow.id)
        toast.success('Workflow turned off')
      } else {
        if (dirty) await persist()
        await activate.mutateAsync(workflow.id)
        toast.success('Workflow is on. It runs with your permissions.')
      }
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }

  return (
    <BuilderContext.Provider value={{ defs, issues: issuesByNode(issues), readOnly }}>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Button variant="ghost" size="icon-sm" asChild><Link to="/app/workflows" aria-label="Back to workflows"><ArrowLeft /></Link></Button>
        <div className="min-w-0 flex-1">
          <Label htmlFor="wf-title" className="sr-only">Workflow name</Label>
          <Input
            id="wf-title"
            value={name}
            maxLength={120}
            disabled={readOnly}
            onChange={(e) => setName(e.target.value)}
            className="h-9 max-w-md border-transparent bg-transparent px-1 text-lg font-semibold shadow-none hover:border-input focus-visible:border-input"
          />
          <p className="px-1 text-xs text-muted-foreground">
            Version {workflow.version}
            {workflow.is_active && workflow.run_as && ` · runs with ${workflow.run_as.full_name}'s permissions`}
            {dirty && ' · unsaved changes'}
          </p>
        </div>
        <Badge variant={workflow.is_active ? 'success' : 'neutral'}>{workflow.is_active ? 'On' : 'Off'}</Badge>
        {errors.length > 0 && (
          <Badge variant="danger"><CircleAlert className="size-3" /> {errors.length} {errors.length === 1 ? 'problem' : 'problems'}</Badge>
        )}
        {!readOnly && (
          <>
            <Button variant="outline" onClick={() => setTesting(true)}><FlaskConical /> Test</Button>
            <Button variant="outline" onClick={onSave} loading={save.isPending} disabled={!dirty}><Save /> Save</Button>
            <Button
              variant={workflow.is_active ? 'outline' : 'default'}
              onClick={onToggle}
              loading={activate.isPending || deactivate.isPending}
              disabled={!workflow.is_active && errors.length > 0}
              title={!workflow.is_active && errors.length > 0 ? 'Fix the problems first' : undefined}
            >
              {workflow.is_active ? <><PowerOff /> Turn off</> : <><Power /> Turn on</>}
            </Button>
          </>
        )}
      </div>

      <Tabs defaultValue="builder">
        <TabsList className="mb-3">
          <TabsTrigger value="builder">Builder</TabsTrigger>
          <TabsTrigger value="runs">Runs</TabsTrigger>
          <TabsTrigger value="errors">Errors</TabsTrigger>
        </TabsList>
        <TabsContent value="builder">
          {issues.some((i) => !i.node_id) && (
            <div className="mb-3 space-y-1 rounded-md border border-destructive/30 bg-destructive-soft/50 p-3 text-[13px]">
              {issues.filter((i) => !i.node_id).map((i) => (
                <p key={i.code} className={i.level === 'error' ? 'text-destructive' : 'text-warning'}>{i.message}</p>
              ))}
            </div>
          )}
          <div className="grid gap-4 lg:grid-cols-[220px_minmax(0,1fr)_300px]">
            {!readOnly ? <Palette registry={registry} onAdd={addStep} /> : <div className="hidden lg:block" />}
            <Card className="h-[68vh] overflow-hidden p-0" onDragOver={(e) => { e.preventDefault(); e.dataTransfer.dropEffect = 'move' }} onDrop={onDrop}>
              <ReactFlow
                nodes={nodes}
                edges={edges}
                nodeTypes={NODE_TYPES}
                onNodesChange={onNodesChange}
                onEdgesChange={onEdgesChange}
                onConnect={onConnect}
                nodesConnectable={!readOnly}
                nodesDraggable={!readOnly}
                deleteKeyCode={readOnly ? null : ['Backspace', 'Delete']}
                fitView
                fitViewOptions={{ maxZoom: 1 }}
                proOptions={{ hideAttribution: true }}
              >
                <Background gap={20} />
                <Controls showInteractive={false} />
              </ReactFlow>
            </Card>
            <Card className="h-fit p-4 lg:max-h-[68vh] lg:overflow-y-auto">
              <ConfigPanel
                nodeId={selected?.id ?? null}
                type={selected?.data.type}
                config={selected?.data.config}
                triggerDef={triggerDef}
                runVariables={registry.run_variables}
                onChange={(cfg) => selected && updateConfig(selected.id, cfg)}
                onDelete={() => selected && removeStep(selected.id)}
              />
            </Card>
          </div>
        </TabsContent>
        <TabsContent value="runs"><Card className="p-4"><RunsPanel workflowId={workflow.id} errorsOnly={false} /></Card></TabsContent>
        <TabsContent value="errors"><Card className="p-4"><RunsPanel workflowId={workflow.id} errorsOnly /></Card></TabsContent>
      </Tabs>

      <TestDialog open={testing} onOpenChange={setTesting} workflowId={workflow.id} graph={graph} triggerType={triggerNode?.data.type} defs={defs} />
    </BuilderContext.Provider>
  )
}

function Palette({ registry, onAdd }: { registry: Registry; onAdd: (def: NodeDef) => void }) {
  return (
    <Card className="h-fit space-y-4 p-3 lg:max-h-[68vh] lg:overflow-y-auto">
      <p className="text-xs text-muted-foreground">Drag a step onto the canvas, or click to add it. Connect steps by dragging from a dot.</p>
      {KIND_ORDER.map((kind) => {
        const items = registry.nodes.filter((n) => n.kind === kind)
        if (!items.length) return null
        return (
          <div key={kind}>
            <h3 className="mb-1.5 text-[11px] font-medium tracking-wide text-muted-foreground uppercase">{KIND_LABEL[kind]}s</h3>
            <ul className="space-y-1">
              {items.map((def) => {
                return (
                  <li key={def.type}>
                    <button
                      type="button"
                      draggable={def.available}
                      disabled={!def.available}
                      onDragStart={(e) => { e.dataTransfer.setData(DRAG_TYPE, def.type); e.dataTransfer.effectAllowed = 'move' }}
                      onClick={() => onAdd(def)}
                      title={def.available ? def.description : def.available_note}
                      aria-label={`Add ${def.label}`}
                      className={cn(
                        'flex w-full items-center gap-2 rounded-md border bg-card px-2 py-1.5 text-left text-[13px]',
                        def.available ? 'cursor-grab hover:border-primary/40 hover:bg-muted' : 'cursor-not-allowed opacity-50',
                      )}
                    >
                      <NodeIcon name={def.icon} className="size-4 shrink-0 text-muted-foreground" />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate">{def.label}</span>
                        {!def.available && <span className="block truncate text-[11px] text-muted-foreground">{def.available_note}</span>}
                      </span>
                    </button>
                  </li>
                )
              })}
            </ul>
          </div>
        )
      })}
    </Card>
  )
}

const SAMPLE = '__sample__'

function TestDialog({ open, onOpenChange, workflowId, graph, triggerType, defs }: {
  open: boolean
  onOpenChange: (v: boolean) => void
  workflowId: string
  graph: Graph
  triggerType?: string
  defs: Map<string, NodeDef>
}) {
  const { orgId } = useWorkspaceInfo()
  const records = useTestRecords(orgId, triggerType, open)
  const test = useTestWorkflow(orgId, workflowId)
  const [record, setRecord] = useState(SAMPLE)
  const [result, setResult] = useState<ExecutionDetail | null>(null)

  const run = () =>
    test.mutateAsync({ graph, record_id: record === SAMPLE ? null : record }).then(setResult, (e) => toast.error(errorMessage(e)))

  return (
    <Dialog open={open} onOpenChange={(v) => { onOpenChange(v); if (!v) setResult(null) }}>
      <DialogContent className="max-h-[85vh] max-w-2xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Test the workflow</DialogTitle>
          <DialogDescription>
            A test walks every step with the current changes, saved or not. Nothing is created, changed or sent, and no AI is called; each step says what it would do.
          </DialogDescription>
        </DialogHeader>
        <div className="grid gap-1.5">
          <Label htmlFor="wf-test-record">Run it with</Label>
          <Select value={record} onValueChange={setRecord}>
            <SelectTrigger id="wf-test-record"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value={SAMPLE}>Sample data</SelectItem>
              {(records.data ?? []).map((r) => <SelectItem key={r.id} value={r.id}>{r.label}</SelectItem>)}
            </SelectContent>
          </Select>
          <p className="text-xs text-muted-foreground">Pick a real record to check the conditions against your data.</p>
        </div>
        {result && (
          <div className="rounded-md border p-3">
            <p className="mb-3 text-sm font-medium">
              {result.status === 'succeeded' ? 'The test ran to the end.' : result.status === 'failed' ? 'The test stopped with an error.' : `The test ended as: ${result.status}.`}
            </p>
            <RunResult run={result} defs={defs} />
          </div>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>Close</Button>
          <Button onClick={run} loading={test.isPending} disabled={!triggerType}><FlaskConical /> {result ? 'Run test again' : 'Run test'}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
