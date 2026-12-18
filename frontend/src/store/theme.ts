import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export type ThemePref = 'light' | 'dark' | 'system'

interface ThemeState {
  preference: ThemePref
  resolved: 'light' | 'dark'
  setPreference: (p: ThemePref) => void
  sync: () => void
}

const media = typeof window !== 'undefined' ? window.matchMedia?.('(prefers-color-scheme: dark)') : undefined

function resolve(p: ThemePref): 'light' | 'dark' {
  if (p === 'system') return media?.matches ? 'dark' : 'light'
  return p
}

function apply(mode: 'light' | 'dark') {
  document.documentElement.classList.toggle('dark', mode === 'dark')
  document.documentElement.style.colorScheme = mode
}

export const useThemeStore = create<ThemeState>()(
  persist(
    (set, get) => ({
      preference: 'system',
      resolved: resolve('system'),
      setPreference: (preference) => {
        const resolved = resolve(preference)
        apply(resolved)
        set({ preference, resolved })
      },
      sync: () => {
        const resolved = resolve(get().preference)
        apply(resolved)
        set({ resolved })
      },
    }),
    { name: 'wp.theme', partialize: (s) => ({ preference: s.preference }) },
  ),
)

media?.addEventListener?.('change', () => useThemeStore.getState().sync())
