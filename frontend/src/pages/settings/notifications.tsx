import { toast } from 'sonner'
import { ErrorState } from '@/components/app/states'
import { CalendarFeedCard } from '@/components/integrations/calendar-feed-card'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { Skeleton } from '@/components/ui/skeleton'
import { useNotificationPreferences, useSavePreferences } from '@/features/notifications/api'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { errorMessage } from '@/lib/errors'
import type { NotificationPreference } from '@/types/finance'

export function NotificationSettingsPage() {
  const { orgId, workspace } = useWorkspaceInfo()
  const prefs = useNotificationPreferences(orgId)
  const save = useSavePreferences(orgId)

  const toggle = (p: NotificationPreference, field: 'in_app' | 'email', value: boolean) =>
    save.mutate([{ kind: p.kind, in_app: p.in_app, email: p.email, [field]: value }], {
      onSuccess: () => toast.success('Saved'),
      onError: (e) => toast.error(errorMessage(e)),
    })

  return (
    <div className="space-y-4">
    <Card>
      <CardHeader>
        <CardTitle>Notifications</CardTitle>
        <CardDescription>What reaches you in {workspace.organization.name}, and how. These settings are yours alone.</CardDescription>
      </CardHeader>
      <CardContent className="pt-0">
        {prefs.isLoading ? (
          <Skeleton className="h-48" />
        ) : prefs.isError ? (
          <ErrorState message={errorMessage(prefs.error)} onRetry={() => prefs.refetch()} />
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-muted-foreground">
                <th className="py-2 font-medium">Kind</th>
                <th className="w-24 py-2 text-center font-medium">In the app</th>
                <th className="w-24 py-2 text-center font-medium">Email</th>
              </tr>
            </thead>
            <tbody>
              {prefs.data!.map((p) => (
                <tr key={p.kind} className="border-t">
                  <td className="py-2.5">{p.label}</td>
                  <td className="py-2.5 text-center">
                    <Checkbox aria-label={`${p.label} in the app`} checked={p.in_app} disabled={save.isPending} onCheckedChange={(v) => toggle(p, 'in_app', v === true)} />
                  </td>
                  <td className="py-2.5 text-center">
                    <Checkbox aria-label={`${p.label} by email`} checked={p.email} disabled={save.isPending} onCheckedChange={(v) => toggle(p, 'email', v === true)} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </CardContent>
    </Card>
    <CalendarFeedCard orgId={orgId} />
    </div>
  )
}
