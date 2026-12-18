export interface UserMini {
  id: string
  full_name: string
  email: string
  avatar_url: string
  job_title: string
}

export type ProjectStatus = 'planning' | 'active' | 'on_hold' | 'completed' | 'cancelled'
export type Priority = 'low' | 'medium' | 'high' | 'urgent'
export type TaskStatus = 'backlog' | 'todo' | 'in_progress' | 'review' | 'done'

export interface ClientMini {
  id: string
  name: string
  company: string
}

export interface Project {
  id: string
  name: string
  key: string
  description: string
  status: ProjectStatus
  priority: Priority
  color: string
  start_date: string | null
  due_date: string | null
  budget?: string | null
  currency: string
  client: ClientMini | null
  lead: UserMini | null
  task_count: number
  done_count: number
  overdue_count: number
  member_count: number
  progress: number
  can_manage: boolean
  completed_at: string | null
  created_at: string
  updated_at: string
}

export interface ProjectInput {
  name: string
  key?: string
  description?: string
  status?: ProjectStatus
  priority?: Priority
  color?: string
  start_date?: string | null
  due_date?: string | null
  budget?: string | null
  currency?: string
  client?: string | null
  lead?: string | null
  member_ids?: string[]
}

export interface ProjectMember {
  id: string
  user: UserMini
  role: 'lead' | 'member'
  created_at: string
}

export interface Milestone {
  id: string
  project: string
  title: string
  description: string
  start_date: string | null
  due_date: string | null
  status: 'open' | 'done'
  position: number
  completed_at: string | null
  task_count: number
  done_count: number
  created_at: string
}

export interface Task {
  id: string
  code: string
  number: number
  project: { id: string; name: string; key: string; color: string }
  milestone: string | null
  milestone_title: string | null
  title: string
  description: string
  status: TaskStatus
  priority: Priority
  assignee: UserMini | null
  reporter: UserMini | null
  start_date: string | null
  due_date: string | null
  estimate_hours: string | null
  labels: string[]
  position: number
  completed_at: string | null
  is_overdue: boolean
  subtask_count: number
  subtask_done: number
  comment_count: number
  editable_fields: string[]
  created_at: string
  updated_at: string
}

export interface TaskInput {
  project?: string
  milestone?: string | null
  title?: string
  description?: string
  status?: TaskStatus
  priority?: Priority
  assignee?: string | null
  start_date?: string | null
  due_date?: string | null
  estimate_hours?: string | null
  labels?: string[]
}

export interface SubTask {
  id: string
  title: string
  is_done: boolean
  position: number
  completed_at: string | null
  created_at: string
}

export interface Comment {
  id: string
  author: UserMini | null
  body: string
  is_internal: boolean
  edited_at: string | null
  created_at: string
}

export interface Activity {
  id: string
  verb: string
  field: string
  from_value: string
  to_value: string
  actor: UserMini | null
  task: string | null
  task_code: string | null
  task_title: string | null
  project: string
  project_name: string
  created_at: string
}

export interface Client {
  id: string
  name: string
  company: string
  email: string
  phone: string
  website: string
  industry: string
  country: string
  notes: string
  status: 'lead' | 'active' | 'inactive'
  portal_users: UserMini[]
  project_count: number
  active_project_count: number
  open_request_count: number
  created_at: string
  updated_at: string
}

export interface ClientInput {
  name: string
  company?: string
  email?: string
  phone?: string
  website?: string
  industry?: string
  country?: string
  notes?: string
  status?: Client['status']
  portal_user_ids?: string[]
}

export interface ClientRequest {
  id: string
  client: string
  client_name: string
  project: string | null
  project_name: string | null
  kind: 'change' | 'feature' | 'support' | 'project'
  title: string
  description: string
  status: 'new' | 'accepted' | 'declined'
  submitted_by: UserMini | null
  response: string
  responded_by: UserMini | null
  responded_at: string | null
  created_at: string
}

export interface MilestoneLite {
  id: string
  title: string
  status?: 'open' | 'done'
  due_date: string | null
  project: { id: string; name: string; color: string }
}

export interface WorkloadRow {
  membership_id: string
  user: UserMini
  role: string
  role_name: string
  title: string
  skills: string[]
  weekly_capacity_hours: number
  open_tasks: number
  in_progress: number
  overdue: number
  done_14d: number
  open_hours: number
  load_percent: number | null
}

export interface Dashboard {
  role: string
  stats: {
    active_projects: number
    total_projects: number
    open_tasks: number
    overdue_tasks: number
    completed_this_week: number
    due_this_week: number
    my_open_tasks: number
    my_overdue_tasks: number
    active_clients?: number
  }
  my_tasks: Task[]
  projects: Project[]
  status_breakdown: { status: TaskStatus; label: string; count: number }[]
  upcoming_milestones: MilestoneLite[]
  activity: Activity[]
  completion_trend: { week: string; done: number; created: number }[]
  workload?: WorkloadRow[]
}

export interface Portal {
  accounts: ClientMini[]
  projects: Project[]
  milestones: MilestoneLite[]
  activity: Activity[]
  requests: ClientRequest[]
}
