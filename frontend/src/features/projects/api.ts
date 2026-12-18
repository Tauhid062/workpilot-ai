import { keepPreviousData, useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { api, qs } from '@/services/api'
import type { Paginated } from '@/types/api'
import type {
  Activity,
  Comment,
  Dashboard,
  Milestone,
  Project,
  ProjectInput,
  ProjectMember,
  SubTask,
  Task,
  TaskInput,
  TaskStatus,
  WorkloadRow,
} from '@/types/work'

type Params = Record<string, string | number | boolean | undefined | null>
const base = (orgId: string) => `/organizations/${orgId}`

export const workKeys = {
  projects: (orgId: string) => ['projects', orgId] as const,
  project: (orgId: string, id: string) => ['projects', orgId, 'detail', id] as const,
  tasks: (orgId: string) => ['tasks', orgId] as const,
  task: (orgId: string, id: string) => ['tasks', orgId, 'detail', id] as const,
  milestones: (orgId: string) => ['milestones', orgId] as const,
}

/** Anything that changes tasks also changes counts on projects and the dashboard. */
export function invalidateWork(qc: QueryClient, orgId: string) {
  qc.invalidateQueries({ queryKey: ['tasks', orgId] })
  qc.invalidateQueries({ queryKey: ['projects', orgId] })
  qc.invalidateQueries({ queryKey: ['milestones', orgId] })
  qc.invalidateQueries({ queryKey: ['dashboard', orgId] })
  qc.invalidateQueries({ queryKey: ['activity', orgId] })
  qc.invalidateQueries({ queryKey: ['workload', orgId] })
}

// --- projects ------------------------------------------------------------------
export function useProjects(orgId: string, params: Params = {}) {
  return useQuery({
    queryKey: [...workKeys.projects(orgId), 'list', params],
    queryFn: () => api<Paginated<Project>>(`${base(orgId)}/projects/${qs(params)}`),
    placeholderData: keepPreviousData,
  })
}

export function useProject(orgId: string, id: string | undefined) {
  return useQuery({
    queryKey: workKeys.project(orgId, id ?? ''),
    queryFn: () => api<Project>(`${base(orgId)}/projects/${id}/`),
    enabled: !!id,
  })
}

export function useSaveProject(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id?: string; body: Partial<ProjectInput> }) =>
      id
        ? api<Project>(`${base(orgId)}/projects/${id}/`, { method: 'PATCH', body })
        : api<Project>(`${base(orgId)}/projects/`, { method: 'POST', body }),
    onSuccess: () => invalidateWork(qc, orgId),
  })
}

export function useDeleteProject(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<void>(`${base(orgId)}/projects/${id}/`, { method: 'DELETE' }),
    onSuccess: () => invalidateWork(qc, orgId),
  })
}

export function useProjectMembers(orgId: string, projectId: string) {
  return useQuery({
    queryKey: [...workKeys.project(orgId, projectId), 'members'],
    queryFn: () => api<ProjectMember[]>(`${base(orgId)}/projects/${projectId}/members/`),
    enabled: !!projectId,
  })
}

export function useProjectMemberActions(orgId: string, projectId: string) {
  const qc = useQueryClient()
  const done = () => invalidateWork(qc, orgId)
  return {
    add: useMutation({
      mutationFn: (body: { user: string; role?: 'lead' | 'member' }) =>
        api<ProjectMember>(`${base(orgId)}/projects/${projectId}/members/`, { method: 'POST', body }),
      onSuccess: done,
    }),
    remove: useMutation({
      mutationFn: (userId: string) =>
        api<void>(`${base(orgId)}/projects/${projectId}/members/${userId}/`, { method: 'DELETE' }),
      onSuccess: done,
    }),
  }
}

export function useProjectActivity(orgId: string, projectId: string, page = 1) {
  return useQuery({
    queryKey: ['activity', orgId, projectId, page],
    queryFn: () => api<Paginated<Activity>>(`${base(orgId)}/projects/${projectId}/activity/${qs({ page })}`),
    placeholderData: keepPreviousData,
  })
}

// --- milestones ----------------------------------------------------------------
export function useMilestones(orgId: string, params: Params, enabled = true) {
  return useQuery({
    queryKey: [...workKeys.milestones(orgId), params],
    queryFn: () => api<Paginated<Milestone>>(`${base(orgId)}/milestones/${qs({ page_size: 200, ...params })}`),
    enabled: enabled && (!('project' in params) || !!params.project),
  })
}

export function useSaveMilestone(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id?: string; body: Partial<Milestone> }) =>
      id
        ? api<Milestone>(`${base(orgId)}/milestones/${id}/`, { method: 'PATCH', body })
        : api<Milestone>(`${base(orgId)}/milestones/`, { method: 'POST', body }),
    onSuccess: () => invalidateWork(qc, orgId),
  })
}

export function useDeleteMilestone(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<void>(`${base(orgId)}/milestones/${id}/`, { method: 'DELETE' }),
    onSuccess: () => invalidateWork(qc, orgId),
  })
}

// --- tasks ---------------------------------------------------------------------
export function useTasks(orgId: string, params: Params, enabled = true) {
  return useQuery({
    queryKey: [...workKeys.tasks(orgId), 'list', params],
    queryFn: () => api<Paginated<Task>>(`${base(orgId)}/tasks/${qs({ page_size: 500, ...params })}`),
    placeholderData: keepPreviousData,
    enabled,
  })
}

export function useTask(orgId: string, id: string | null) {
  return useQuery({
    queryKey: workKeys.task(orgId, id ?? ''),
    queryFn: () => api<Task>(`${base(orgId)}/tasks/${id}/`),
    enabled: !!id,
  })
}

export function useSaveTask(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id?: string; body: TaskInput }) =>
      id
        ? api<Task>(`${base(orgId)}/tasks/${id}/`, { method: 'PATCH', body })
        : api<Task>(`${base(orgId)}/tasks/`, { method: 'POST', body }),
    onSuccess: (task) => {
      qc.setQueryData(workKeys.task(orgId, task.id), task)
      invalidateWork(qc, orgId)
    },
  })
}

export function useDeleteTask(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<void>(`${base(orgId)}/tasks/${id}/`, { method: 'DELETE' }),
    onSuccess: () => invalidateWork(qc, orgId),
  })
}

export interface MoveInput {
  id: string
  status: TaskStatus
  after_id?: string | null
  before_id?: string | null
}

export function useMoveTask(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: MoveInput) => api<Task>(`${base(orgId)}/tasks/${id}/move/`, { method: 'POST', body }),
    // The board updates optimistically; refetch either way so it always ends
    // up showing what the server saved.
    onSettled: () => invalidateWork(qc, orgId),
  })
}

export function useSubtasks(orgId: string, taskId: string) {
  return useQuery({
    queryKey: [...workKeys.task(orgId, taskId), 'subtasks'],
    queryFn: () => api<SubTask[]>(`${base(orgId)}/tasks/${taskId}/subtasks/`),
  })
}

export function useSubtaskActions(orgId: string, taskId: string) {
  const qc = useQueryClient()
  const done = () => {
    qc.invalidateQueries({ queryKey: workKeys.task(orgId, taskId) })
    qc.invalidateQueries({ queryKey: ['tasks', orgId, 'list'] })
  }
  return {
    add: useMutation({
      mutationFn: (title: string) =>
        api<SubTask>(`${base(orgId)}/tasks/${taskId}/subtasks/`, { method: 'POST', body: { title } }),
      onSuccess: done,
    }),
    update: useMutation({
      mutationFn: ({ id, ...body }: { id: string; is_done?: boolean; title?: string }) =>
        api<SubTask>(`${base(orgId)}/subtasks/${id}/`, { method: 'PATCH', body }),
      onSuccess: done,
    }),
    remove: useMutation({
      mutationFn: (id: string) => api<void>(`${base(orgId)}/subtasks/${id}/`, { method: 'DELETE' }),
      onSuccess: done,
    }),
  }
}

export function useComments(orgId: string, taskId: string) {
  return useQuery({
    queryKey: [...workKeys.task(orgId, taskId), 'comments'],
    queryFn: () => api<Comment[]>(`${base(orgId)}/tasks/${taskId}/comments/`),
  })
}

export function useCommentActions(orgId: string, taskId: string) {
  const qc = useQueryClient()
  const done = () => {
    qc.invalidateQueries({ queryKey: workKeys.task(orgId, taskId) })
    qc.invalidateQueries({ queryKey: ['tasks', orgId, 'list'] })
  }
  return {
    add: useMutation({
      mutationFn: (body: { body: string; is_internal?: boolean }) =>
        api<Comment>(`${base(orgId)}/tasks/${taskId}/comments/`, { method: 'POST', body }),
      onSuccess: done,
    }),
    edit: useMutation({
      mutationFn: ({ id, body }: { id: string; body: string }) =>
        api<Comment>(`${base(orgId)}/comments/${id}/`, { method: 'PATCH', body: { body } }),
      onSuccess: done,
    }),
    remove: useMutation({
      mutationFn: (id: string) => api<void>(`${base(orgId)}/comments/${id}/`, { method: 'DELETE' }),
      onSuccess: done,
    }),
  }
}

export function useTaskActivity(orgId: string, taskId: string) {
  return useQuery({
    queryKey: [...workKeys.task(orgId, taskId), 'activity'],
    queryFn: () => api<Activity[]>(`${base(orgId)}/tasks/${taskId}/activity/`),
  })
}

// --- insights ------------------------------------------------------------------
export function useDashboard(orgId: string) {
  return useQuery({
    queryKey: ['dashboard', orgId],
    queryFn: () => api<Dashboard>(`${base(orgId)}/dashboard/`),
  })
}

export function useWorkload(orgId: string, enabled = true) {
  return useQuery({
    queryKey: ['workload', orgId],
    queryFn: () => api<WorkloadRow[]>(`${base(orgId)}/workload/`),
    enabled,
  })
}

export function useUpdateMemberProfile(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ membershipId, ...body }: { membershipId: string; skills?: string[]; weekly_capacity_hours?: number }) =>
      api(`${base(orgId)}/workload/${membershipId}/`, { method: 'PATCH', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['workload', orgId] }),
  })
}

/** Active workspace members who can be given work (everyone but clients). */
export function useTeamOptions(orgId: string, enabled = true) {
  return useQuery({
    queryKey: ['members', orgId, 'team-options'],
    queryFn: () =>
      api<Paginated<import('@/types/api').Member>>(`/organizations/${orgId}/members/${qs({ page_size: 100, status: 'active' })}`),
    select: (d) => d.results.filter((m) => m.role !== 'client'),
    enabled,
    staleTime: 60_000,
  })
}
