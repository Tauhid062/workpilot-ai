import { ArrowLeft, MessagesSquare, Plus, Send } from 'lucide-react'
import { type FormEvent, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'
import { FormField } from '@/components/app/form-field'
import { NativeSelect } from '@/components/app/native-select'
import { PageHeader } from '@/components/app/page-header'
import { EmptyState, ErrorState } from '@/components/app/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { type Thread, usePostMessage, useStartThread, useThreadMessages, useThreads } from '@/features/messages/api'
import { useProjects } from '@/features/projects/api'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { errorMessage } from '@/lib/errors'
import { cn, formatDate, timeAgo } from '@/lib/utils'

export function MessagesPage() {
  const { orgId, isClient } = useWorkspaceInfo()
  const { threadId } = useParams()
  const [project, setProject] = useState('')
  const threads = useThreads(orgId, { project: project || undefined })
  const projects = useProjects(orgId, { page_size: 100 })
  const [creating, setCreating] = useState(false)
  const navigate = useNavigate()
  const list = threads.data?.results ?? []
  const current = list.find((t) => t.id === threadId)

  return (
    <div className="space-y-6">
      <PageHeader
        title="Messages"
        description={isClient ? 'Talk to the team working on your projects.' : 'Project conversations with your clients.'}
        actions={<Button type="button" onClick={() => setCreating(true)}><Plus className="size-4" /> New conversation</Button>}
      />
      <div className="grid gap-4 lg:grid-cols-[22rem_1fr]">
        <Card className={cn('overflow-hidden p-0', threadId && 'hidden lg:block')}>
          <div className="border-b p-3">
            <NativeSelect aria-label="Filter by project" value={project} onChange={(e) => setProject(e.target.value)}>
              <option value="">All projects</option>
              {(projects.data?.results ?? []).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </NativeSelect>
          </div>
          {threads.isLoading ? (
            <div className="space-y-2 p-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-14" />)}</div>
          ) : threads.isError ? (
            <ErrorState message={errorMessage(threads.error)} onRetry={() => threads.refetch()} />
          ) : list.length === 0 ? (
            <EmptyState icon={MessagesSquare} title="No conversations yet" description="Start one about any of your projects." />
          ) : (
            <ul className="divide-y" aria-label="Conversations">
              {list.map((t) => <ThreadRow key={t.id} t={t} active={t.id === threadId} />)}
            </ul>
          )}
        </Card>
        <div className={cn(!threadId && 'hidden lg:block')}>
          {threadId ? (
            <ThreadView orgId={orgId} threadId={threadId} thread={current} />
          ) : (
            <Card className="flex h-full min-h-64 items-center justify-center p-6 text-sm text-muted-foreground">Pick a conversation.</Card>
          )}
        </div>
      </div>
      {creating && (
        <NewThreadDialog
          orgId={orgId}
          onClose={() => setCreating(false)}
          onCreated={(id) => {
            setCreating(false)
            navigate(`/app/messages/${id}`)
          }}
        />
      )}
    </div>
  )
}

function ThreadRow({ t, active }: { t: Thread; active: boolean }) {
  return (
    <li>
      <Link to={`/app/messages/${t.id}`} className={cn('block p-3 hover:bg-muted/50', active && 'bg-muted')}>
        <div className="flex items-center justify-between gap-2">
          <span className={cn('truncate text-sm', t.unread_count > 0 ? 'font-semibold' : 'font-medium')}>{t.subject}</span>
          {t.unread_count > 0 && <Badge variant="info" aria-label={`${t.unread_count} unread`}>{t.unread_count}</Badge>}
        </div>
        <p className="truncate text-xs text-muted-foreground">
          {t.project.name}{t.project.client_name ? ` · ${t.project.client_name}` : ''} · {timeAgo(t.last_message_at)}
        </p>
        {t.last_message && <p className="mt-1 truncate text-xs text-muted-foreground">{t.last_message.author_name}: {t.last_message.body}</p>}
      </Link>
    </li>
  )
}

function ThreadView({ orgId, threadId, thread }: { orgId: string; threadId: string; thread?: Thread }) {
  const messages = useThreadMessages(orgId, threadId)
  const send = usePostMessage(orgId, threadId)
  const [body, setBody] = useState('')
  const end = useRef<HTMLDivElement>(null)
  const count = messages.data?.length ?? 0

  useEffect(() => {
    end.current?.scrollIntoView?.({ block: 'end' })
  }, [count])

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!body.trim()) return
    send.mutateAsync(body).then(() => setBody(''), (err) => toast.error(errorMessage(err)))
  }

  return (
    <Card className="flex min-h-[28rem] flex-col p-0">
      <div className="flex items-center gap-2 border-b p-3">
        <Button asChild variant="ghost" size="icon" className="lg:hidden"><Link to="/app/messages" aria-label="Back"><ArrowLeft className="size-4" /></Link></Button>
        <div className="min-w-0">
          <h2 className="truncate font-semibold">{thread?.subject ?? 'Conversation'}</h2>
          {thread && <p className="text-xs text-muted-foreground">{thread.project.name}</p>}
        </div>
      </div>
      <div className="flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite">
        {messages.isLoading && <Skeleton className="h-20" />}
        {messages.isError && <ErrorState message={errorMessage(messages.error)} onRetry={() => messages.refetch()} />}
        {(messages.data ?? []).map((m) => (
          <div key={m.id} className={cn('flex', m.is_mine ? 'justify-end' : 'justify-start')}>
            <div className={cn('max-w-[80%] rounded-lg px-3 py-2 text-sm', m.is_mine ? 'bg-primary text-primary-foreground' : 'bg-muted')}>
              <p className="mb-0.5 text-xs opacity-80">
                {m.is_mine ? 'You' : m.author?.full_name ?? 'Former member'}
                {m.author_is_client && !m.is_mine ? ' (client)' : ''} · {formatDate(m.created_at, { dateStyle: 'medium', timeStyle: 'short' })}
              </p>
              <p className="whitespace-pre-wrap break-words">{m.body}</p>
            </div>
          </div>
        ))}
        <div ref={end} />
      </div>
      <form onSubmit={submit} className="flex gap-2 border-t p-3">
        <Textarea
          aria-label="Message"
          placeholder="Write a message"
          value={body}
          onChange={(e) => setBody(e.target.value)}
          rows={2}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) submit(e)
          }}
        />
        <Button type="submit" disabled={!body.trim() || send.isPending}><Send className="size-4" /> Send</Button>
      </form>
    </Card>
  )
}

function NewThreadDialog({ orgId, onClose, onCreated }: { orgId: string; onClose: () => void; onCreated: (id: string) => void }) {
  const projects = useProjects(orgId, { page_size: 100 })
  const start = useStartThread(orgId)
  const [project, setProject] = useState('')
  const [subject, setSubject] = useState('')
  const [body, setBody] = useState('')
  const ready = project && subject.trim() && body.trim()

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!ready) return
    start.mutateAsync({ project, subject, body }).then((t) => onCreated(t.id), (err) => toast.error(errorMessage(err)))
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>New conversation</DialogTitle>
          <DialogDescription>Everyone on the project sees it, including the client.</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-4">
          <FormField id="msg-project" label="Project">
            <NativeSelect id="msg-project" value={project} onChange={(e) => setProject(e.target.value)}>
              <option value="">Choose a project</option>
              {(projects.data?.results ?? []).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </NativeSelect>
          </FormField>
          <FormField id="msg-subject" label="Subject">
            <Input id="msg-subject" value={subject} onChange={(e) => setSubject(e.target.value)} maxLength={200} />
          </FormField>
          <FormField id="msg-body" label="Message">
            <Textarea id="msg-body" value={body} onChange={(e) => setBody(e.target.value)} rows={5} />
          </FormField>
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={!ready || start.isPending}>Start conversation</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
