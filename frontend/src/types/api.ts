export type RoleKey = 'owner' | 'project_manager' | 'developer' | 'freelancer' | 'client'
export type AccountType = 'freelancer' | 'company_owner' | 'employee' | 'client'

export interface User {
  id: string
  email: string
  full_name: string
  job_title: string
  avatar_url: string
  timezone: string
  account_type: AccountType | ''
  work_type: string
  team_size: string
  goals: string[]
  is_email_verified: boolean
  is_onboarded: boolean
  is_super_admin: boolean
  last_active_organization: string | null
  date_joined: string
}

export interface Organization {
  id: string
  name: string
  slug: string
  kind: 'company' | 'freelancer'
  plan: 'free' | 'freelancer' | 'professional' | 'agency' | 'enterprise'
  work_type: string
  team_size: string
  website: string
  logo_url: string
  timezone: string
  currency: string
  created_at: string
}

export interface Workspace {
  organization: Organization
  role: RoleKey
  role_name: string
  permissions: string[]
  member_count: number | null
}

export interface Member {
  id: string
  user: { id: string; email: string; full_name: string; job_title: string; avatar_url: string }
  role: RoleKey
  role_name: string
  status: 'active' | 'suspended'
  title: string
  created_at: string
}

export interface Invitation {
  id: string
  email: string
  role: RoleKey
  role_name: string
  status: 'pending' | 'accepted' | 'revoked' | 'expired'
  message: string
  invited_by_name: string
  expires_at: string
  is_expired: boolean
  created_at: string
  organization_name?: string
}

export interface InvitationPreview {
  organization_name: string
  organization_kind: string
  role: RoleKey
  role_name: string
  email: string
  invited_by_name: string
  status: Invitation['status']
  is_expired: boolean
  expires_at: string
}

export interface Role {
  key: RoleKey
  name: string
  description: string
  permissions: string[]
  assignable_by: RoleKey[]
}

export interface AuditLog {
  id: string
  action: string
  actor_name: string | null
  actor_email: string | null
  organization_name: string | null
  target_type: string
  target_label: string
  metadata: Record<string, unknown>
  ip_address: string | null
  created_at: string
}

export interface Paginated<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface Session {
  access: string
  user: User
}
