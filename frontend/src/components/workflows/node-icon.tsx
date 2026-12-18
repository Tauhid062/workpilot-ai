import { ICONS } from '@/features/workflows/labels'
import { Circle } from 'lucide-react'

export function NodeIcon({ name, className }: { name: string; className?: string }) {
  const Icon = ICONS[name] ?? Circle
  return <Icon className={className} />
}
