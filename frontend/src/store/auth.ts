import { create } from 'zustand'
import type { User } from '@/types/api'

type Status = 'loading' | 'authenticated' | 'anonymous'

interface AuthState {
  status: Status
  access: string | null
  user: User | null
  setSession: (access: string, user: User) => void
  setAccess: (access: string) => void
  setUser: (user: User) => void
  clear: () => void
}

export const useAuthStore = create<AuthState>((set) => ({
  status: 'loading',
  access: null,
  user: null,
  setSession: (access, user) => set({ access, user, status: 'authenticated' }),
  setAccess: (access) => set({ access }),
  setUser: (user) => set({ user }),
  clear: () => set({ access: null, user: null, status: 'anonymous' }),
}))
