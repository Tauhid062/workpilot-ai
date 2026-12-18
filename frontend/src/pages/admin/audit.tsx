import { AuditTable } from '@/components/app/audit-table'
import { useAdminAudit } from '@/features/admin/api'

export function AdminAuditPage() {
  return <AuditTable useData={useAdminAudit} showOrg />
}
