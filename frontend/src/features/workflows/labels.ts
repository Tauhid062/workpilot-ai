import {
  AlarmClock,
  Banknote,
  Bell,
  CalendarX,
  CircleCheck,
  ClipboardList,
  Clock,
  Equal,
  FileText,
  Flag,
  Folder,
  FolderPlus,
  FolderSync,
  GitBranch,
  Hand,
  Inbox,
  Mail,
  PenLine,
  Receipt,
  Shield,
  Signal,
  Sparkles,
  SquarePlus,
  UserCheck,
  UserPlus,
  Wallet,
  type LucideIcon,
} from 'lucide-react'
import type { ApprovalStatus, ExecutionStatus } from '@/types/workflows'

export const ICONS: Record<string, LucideIcon> = {
  'alarm-clock': AlarmClock,
  banknote: Banknote,
  bell: Bell,
  'calendar-x': CalendarX,
  'circle-check': CircleCheck,
  'clipboard-list': ClipboardList,
  clock: Clock,
  equal: Equal,
  'file-text': FileText,
  flag: Flag,
  folder: Folder,
  'folder-plus': FolderPlus,
  'folder-sync': FolderSync,
  github: GitBranch,
  hand: Hand,
  inbox: Inbox,
  mail: Mail,
  'pen-line': PenLine,
  receipt: Receipt,
  shield: Shield,
  signal: Signal,
  sparkles: Sparkles,
  'square-plus': SquarePlus,
  'user-check': UserCheck,
  'user-plus': UserPlus,
  wallet: Wallet,
}

type Tone = 'neutral' | 'success' | 'warning' | 'danger' | 'info' | 'default'

export const RUN_STATUS: Record<ExecutionStatus, { label: string; tone: Tone }> = {
  queued: { label: 'Queued', tone: 'neutral' },
  running: { label: 'Running', tone: 'info' },
  waiting_approval: { label: 'Waiting for approval', tone: 'warning' },
  retrying: { label: 'Retrying', tone: 'warning' },
  succeeded: { label: 'Succeeded', tone: 'success' },
  failed: { label: 'Failed', tone: 'danger' },
  cancelled: { label: 'Cancelled', tone: 'neutral' },
}

export const APPROVAL_STATUS: Record<ApprovalStatus, { label: string; tone: Tone }> = {
  pending: { label: 'Waiting', tone: 'warning' },
  approved: { label: 'Approved', tone: 'success' },
  rejected: { label: 'Rejected', tone: 'danger' },
  expired: { label: 'Expired', tone: 'neutral' },
}

export const OPEN_RUN: ExecutionStatus[] = ['queued', 'running', 'waiting_approval', 'retrying']
