import { create } from 'zustand'
import { persist } from 'zustand/middleware'

interface WorkspaceState {
  activeOrgId: string | null
  setActiveOrg: (id: string | null) => void
}

export const useWorkspaceStore = create<WorkspaceState>()(
  persist((set) => ({ activeOrgId: null, setActiveOrg: (id) => set({ activeOrgId: id }) }), {
    name: 'wp.workspace',
  }),
)
