import { ArrowUp, Bot, CheckCircle2, CircleSlash, Loader2, MessageSquarePlus, Trash2, TriangleAlert } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { DemoModeNotice, EngineBadge } from '@/components/ai/ai-bits'
import { ConfirmDialog } from '@/components/app/confirm-dialog'
import { ErrorState } from '@/components/app/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { useChat, useConversation, useConversations, useDeleteConversation, useResolveAction } from '@/features/ai/api'
import { SUGGESTED_PROMPTS } from '@/features/ai/labels'
import { Markdown } from '@/features/ai/markdown'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { errorMessage } from '@/lib/errors'
import { cn } from '@/lib/utils'
import type { AIMessage, PendingAction, Source } from '@/types/ai'

export function AssistantPage() {
  const { orgId } = useWorkspaceInfo()
  const [params, setParams] = useSearchParams()
  const id = params.get('c') ?? undefined
  const conversations = useConversations(orgId)
  const remove = useDeleteConversation(orgId)
  const open = (c?: string) => setParams(c ? { c } : {}, { replace: false })

  return (
    <div className="flex h-[calc(100dvh-7.5rem)] min-h-[520px] flex-col">
      <div className="mb-4 flex items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight sm:text-2xl">AI assistant</h1>
          <p className="mt-1 text-sm text-muted-foreground">Ask about your projects, tasks and team. It only sees what you can see, and asks before it changes anything.</p>
        </div>
        <Button variant="outline" onClick={() => open()}><MessageSquarePlus /> New chat</Button>
      </div>
      <DemoModeNotice orgId={orgId} />
      <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[240px_minmax(0,1fr)]">
        <Card className="hidden min-h-0 overflow-y-auto p-2 lg:block">
          <p className="px-2 pb-1 pt-1 text-xs font-medium text-muted-foreground">Conversations</p>
          {conversations.isLoading ? (
            <div className="space-y-1.5 p-1">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-8" />)}</div>
          ) : conversations.data?.results.length ? (
            <ul className="space-y-0.5">
              {conversations.data.results.map((c) => (
                <li key={c.id} className="group flex items-center">
                  <button
                    type="button"
                    onClick={() => open(c.id)}
                    className={cn('min-w-0 flex-1 truncate rounded-md px-2 py-1.5 text-left text-sm hover:bg-muted', c.id === id && 'bg-muted font-medium')}
                  >
                    {c.title}
                  </button>
                  <ConfirmDialog
                    trigger={<Button variant="ghost" size="icon-sm" className="opacity-0 group-hover:opacity-100 focus-visible:opacity-100" aria-label={`Delete ${c.title}`}><Trash2 /></Button>}
                    title="Delete this conversation?"
                    description="Its messages are removed. Anything you confirmed stays done."
                    confirmLabel="Delete"
                    onConfirm={() => remove.mutateAsync(c.id).then(() => { if (c.id === id) open() }, (e) => { toast.error(errorMessage(e)); throw e })}
                  />
                </li>
              ))}
            </ul>
          ) : (
            <p className="px-2 py-2 text-sm text-muted-foreground">No conversations yet.</p>
          )}
        </Card>
        <ChatPanel key={id ?? 'new'} conversationId={id} onCreated={(c) => setParams({ c }, { replace: true })} />
      </div>
    </div>
  )
}

function ChatPanel({ conversationId, onCreated }: { conversationId?: string; onCreated: (id: string) => void }) {
  const { orgId } = useWorkspaceInfo()
  const conversation = useConversation(orgId, conversationId)
  const chat = useChat(orgId)
  const [text, setText] = useState('')
  const [sending, setSending] = useState<string | null>(null)
  const [failed, setFailed] = useState<string | null>(null)
  const bottom = useRef<HTMLDivElement>(null)
  const messages = conversation.data?.messages ?? []

  useEffect(() => {
    bottom.current?.scrollIntoView?.({ block: 'end' })
  }, [messages.length, sending])

  const send = async (raw: string) => {
    const message = raw.trim()
    if (!message || chat.isPending) return
    setSending(message)
    setFailed(null)
    setText('')
    try {
      const res = await chat.mutateAsync({ conversation_id: conversationId ?? null, message })
      if (!conversationId) onCreated(res.conversation.id)
      else await conversation.refetch()
    } catch (e) {
      // Keep what they typed and say plainly that no answer came back.
      setText(message)
      setFailed(errorMessage(e))
    } finally {
      setSending(null)
    }
  }

  return (
    <Card className="flex min-h-0 flex-col overflow-hidden p-0">
      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-5 sm:px-6" aria-live="polite">
        {conversationId && conversation.isLoading ? (
          <div className="space-y-4">{[0, 1].map((i) => <Skeleton key={i} className="h-16" />)}</div>
        ) : conversation.isError ? (
          <ErrorState message={errorMessage(conversation.error)} onRetry={() => conversation.refetch()} />
        ) : messages.length === 0 && !sending ? (
          <Welcome onPick={send} />
        ) : (
          <div className="space-y-5">
            {messages.map((m) => <MessageView key={m.id} message={m} />)}
            {sending && (
              <>
                <UserBubble text={sending} />
                <div className="flex items-center gap-2 text-sm text-muted-foreground" role="status">
                  <Loader2 className="size-4 animate-spin" /> Looking through your workspace…
                </div>
              </>
            )}
          </div>
        )}
        {failed && (
          <div role="alert" className="mt-4 flex items-start gap-2 rounded-md bg-destructive-soft px-3 py-2 text-sm text-destructive">
            <TriangleAlert className="mt-0.5 size-4 shrink-0" />
            <span>No answer this time: {failed} Your question is back in the box below.</span>
          </div>
        )}
        <div ref={bottom} />
      </div>
      <form
        className="border-t p-3"
        onSubmit={(e) => {
          e.preventDefault()
          send(text)
        }}
      >
        <div className="flex items-end gap-2">
          <Textarea
            aria-label="Ask the assistant"
            value={text}
            rows={1}
            maxLength={4000}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                send(text)
              }
            }}
            placeholder="Ask about projects, tasks or your team…"
            className="max-h-40 min-h-10 resize-none"
          />
          <Button type="submit" size="icon" aria-label="Send" disabled={!text.trim()} loading={chat.isPending}><ArrowUp /></Button>
        </div>
      </form>
    </Card>
  )
}

function Welcome({ onPick }: { onPick: (q: string) => void }) {
  return (
    <div className="mx-auto flex max-w-lg flex-col items-center py-8 text-center">
      <div className="mb-4 flex size-11 items-center justify-center rounded-xl bg-primary-soft text-primary-soft-foreground"><Bot className="size-5" /></div>
      <h2 className="text-[15px] font-semibold">What do you want to know?</h2>
      <p className="mt-1 text-sm text-muted-foreground">Answers come from your workspace data, with links to where they came from.</p>
      <div className="mt-5 flex flex-wrap justify-center gap-2">
        {SUGGESTED_PROMPTS.map((p) => (
          <Button key={p} variant="outline" size="sm" className="h-auto whitespace-normal py-1.5" onClick={() => onPick(p)}>{p}</Button>
        ))}
      </div>
    </div>
  )
}

function UserBubble({ text }: { text: string }) {
  return (
    <div className="flex justify-end">
      <p className="max-w-[80%] whitespace-pre-wrap rounded-2xl rounded-br-sm bg-primary px-3.5 py-2 text-sm text-primary-foreground">{text}</p>
    </div>
  )
}

function sourceHref(s: Source) {
  if (s.type === 'project') return `/app/projects/${s.id}`
  if (s.type === 'task') return `/app/tasks?task=${s.id}`
  if (s.type === 'member') return '/app/team'
  return null
}

function MessageView({ message }: { message: AIMessage }) {
  if (message.role === 'user') return <UserBubble text={message.content} />
  return (
    <div className="flex gap-3">
      <div className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full bg-primary-soft text-primary-soft-foreground"><Bot className="size-4" /></div>
      <div className="min-w-0 flex-1 space-y-2">
        <Markdown source={message.content} />
        {message.pending_action && <ActionCard message={message} action={message.pending_action} />}
        <div className="flex flex-wrap items-center gap-1.5">
          <EngineBadge meta={message} />
          {message.sources.length > 0 && <span className="text-xs text-muted-foreground">Sources:</span>}
          {message.sources.slice(0, 8).map((s) => {
            const href = sourceHref(s)
            return href ? (
              <Link key={`${s.type}-${s.id}`} to={href}><Badge variant="outline" className="hover:bg-muted">{s.label}</Badge></Link>
            ) : (
              <Badge key={`${s.type}-${s.id}`} variant="outline">{s.label}</Badge>
            )
          })}
          {message.sources.length > 8 && <Badge variant="outline">+{message.sources.length - 8} more</Badge>}
        </div>
      </div>
    </div>
  )
}

/** A change the assistant proposed. Nothing happens until the user confirms. */
function ActionCard({ message, action }: { message: AIMessage; action: PendingAction }) {
  const { orgId } = useWorkspaceInfo()
  const resolve = useResolveAction(orgId)
  const decide = (decision: 'confirm' | 'cancel') =>
    resolve.mutate(
      { messageId: message.id, decision },
      {
        onSuccess: (m) => {
          if (m.pending_action?.status === 'confirmed') toast.success('Done')
        },
        onError: (e) => toast.error(errorMessage(e)),
      },
    )
  const error = action.status === 'failed' ? String(action.result?.error ?? 'It could not be done.') : null
  return (
    <div className={cn('rounded-lg border p-3 text-sm', action.status === 'pending' && 'border-primary/40 bg-primary-soft/40')}>
      <p className="text-xs font-medium text-muted-foreground">
        {action.status === 'pending' ? 'Waiting for your confirmation' : action.status === 'confirmed' ? 'Confirmed' : action.status === 'cancelled' ? 'Cancelled' : 'Failed'}
      </p>
      <p className="mt-1 font-medium">{action.summary}</p>
      {action.status === 'pending' && (
        <div className="mt-3 flex gap-2">
          <Button size="sm" loading={resolve.isPending && resolve.variables?.decision === 'confirm'} disabled={resolve.isPending} onClick={() => decide('confirm')}>
            <CheckCircle2 /> Confirm
          </Button>
          <Button size="sm" variant="outline" disabled={resolve.isPending} onClick={() => decide('cancel')}><CircleSlash /> Cancel</Button>
        </div>
      )}
      {action.status === 'confirmed' && action.result?.task_id != null && (
        <Link to={`/app/tasks?task=${String(action.result.task_id)}`} className="mt-1 inline-block text-xs text-primary hover:underline">
          Open {String(action.result.code ?? 'the task')}
        </Link>
      )}
      {error && <p className="mt-1 text-xs text-destructive">Nothing was changed. {error}</p>}
    </div>
  )
}
