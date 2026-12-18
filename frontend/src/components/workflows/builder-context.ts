import { createContext } from 'react'
import type { Issue, NodeDef } from '@/types/workflows'

export interface BuilderContextValue {
  defs: Map<string, NodeDef>
  issues: Map<string, Issue[]>
  readOnly: boolean
}

export const BuilderContext = createContext<BuilderContextValue>({ defs: new Map(), issues: new Map(), readOnly: true })
