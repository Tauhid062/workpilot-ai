import { Badge } from '@/components/ui/badge'
import type { RoleKey } from '@/types/api'

const variant: Record<RoleKey, 'default' | 'info' | 'neutral' | 'success' | 'warning'> = {
  owner: 'default',
  freelancer: 'default',
  project_manager: 'info',
  developer: 'neutral',
  client: 'warning',
}

export const ROLE_LABELS: Record<RoleKey, string> = {
  owner: 'Company Owner',
  freelancer: 'Freelancer',
  project_manager: 'Project Manager',
  developer: 'Developer',
  client: 'Client',
}

export function RoleBadge({ role }: { role: RoleKey }) {
  return <Badge variant={variant[role]}>{ROLE_LABELS[role]}</Badge>
}
