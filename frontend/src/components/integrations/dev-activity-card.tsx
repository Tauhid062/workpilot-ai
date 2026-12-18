import { CircleDot, ExternalLink, GitCommitHorizontal, GitPullRequest } from 'lucide-react'
import { Link } from 'react-router'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { type ActivityKind, useGitHubActivity } from '@/features/integrations/api'
import { timeAgo } from '@/lib/utils'

const ICON: Record<ActivityKind, typeof GitCommitHorizontal> = { commit: GitCommitHorizontal, pull_request: GitPullRequest, issue: CircleDot }
const KIND: Record<ActivityKind, string> = { commit: 'Commit', pull_request: 'Pull request', issue: 'Issue' }

/** Commits, PRs and issues from GitHub repositories linked to this project. Team only. */
export function DevActivityCard({ orgId, projectId, canManage, onOpenTask }: { orgId: string; projectId: string; canManage: boolean; onOpenTask: (id: string) => void }) {
  const activity = useGitHubActivity(orgId, { project: projectId })
  const items = activity.data ?? []
  if (activity.isLoading || activity.isError) return null
  if (items.length === 0) {
    if (!canManage) return null
    return (
      <p className="mb-4 text-sm text-muted-foreground">
        No GitHub activity. <Link className="underline" to="/app/integrations">Link a repository</Link> to see commits, pull requests and issues here.
      </p>
    )
  }
  return (
    <Card className="mb-4">
      <CardHeader><CardTitle className="flex items-center gap-2"><GitPullRequest className="size-4 text-muted-foreground" /> Development activity</CardTitle></CardHeader>
      <CardContent className="pt-0">
        <ul className="divide-y text-sm" aria-label="Development activity">
          {items.slice(0, 20).map((a) => {
            const Icon = ICON[a.kind]
            return (
              <li key={a.id} className="flex items-start gap-2 py-2">
                <Icon className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-label={KIND[a.kind]} />
                <div className="min-w-0 flex-1">
                  <a href={a.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium hover:underline">
                    {a.number ? `#${a.number} ` : ''}{a.title} <ExternalLink className="size-3" />
                  </a>
                  <p className="text-xs text-muted-foreground">
                    {a.repository} · {a.author || 'unknown'} · {timeAgo(a.occurred_at)}
                    {a.kind !== 'commit' && a.state && <> · {a.state}</>}
                  </p>
                  {a.tasks.length > 0 && (
                    <div className="mt-1 flex flex-wrap gap-1">
                      {a.tasks.map((t) => (
                        <button key={t.id} type="button" onClick={() => onOpenTask(t.id)}>
                          <Badge variant="outline">{t.code}</Badge>
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </li>
            )
          })}
        </ul>
      </CardContent>
    </Card>
  )
}
