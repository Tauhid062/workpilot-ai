import { Navigate } from 'react-router'
import { AuditTable } from '@/components/app/audit-table'
import { useAuditLogs } from '@/features/team/api'
import { useActiveWorkspace } from '@/features/workspace/api'

function useOrgAudit(params: { search?: string; page?: number }) {
  const { workspace } = useActiveWorkspace()
  return useAuditLogs(workspace?.organization.id, params)
}

export function AuditSettingsPage() {
  const { workspace } = useActiveWorkspace()
  if (!workspace!.permissions.includes('audit.view')) return <Navigate to="/app/settings/profile" replace />
  return <AuditTable useData={useOrgAudit} />
}
