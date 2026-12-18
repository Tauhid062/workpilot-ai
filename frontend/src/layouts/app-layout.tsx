import { PanelLeftClose, PanelLeftOpen } from 'lucide-react'
import { useState } from 'react'
import { Outlet } from 'react-router'
import { Logo } from '@/components/app/logo'
import { CommandPalette } from '@/components/shell/command-palette'
import { SidebarNav } from '@/components/shell/sidebar-nav'
import { Topbar } from '@/components/shell/topbar'
import { VerifyEmailBanner } from '@/components/shell/verify-banner'
import { WorkspaceSwitcher } from '@/components/shell/workspace-switcher'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetTitle } from '@/components/ui/sheet'
import { useWorkspaceSync } from '@/features/workspace/use-workspace-sync'
import { cn } from '@/lib/utils'

const COLLAPSE_KEY = 'wp.sidebar.collapsed'

export function AppLayout() {
  useWorkspaceSync()
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(COLLAPSE_KEY) === '1')
  const [searchOpen, setSearchOpen] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)

  const toggle = () => {
    setCollapsed((c) => {
      localStorage.setItem(COLLAPSE_KEY, c ? '0' : '1')
      return !c
    })
  }

  return (
    <div className="flex min-h-dvh">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-card focus:px-3 focus:py-2">
        Skip to content
      </a>
      <aside
        className={cn(
          'sticky top-0 hidden h-dvh shrink-0 flex-col border-r bg-sidebar transition-[width] duration-200 lg:flex',
          collapsed ? 'w-[68px]' : 'w-64',
        )}
      >
        <div className={cn('flex h-14 items-center px-4', collapsed && 'justify-center px-0')}>
          <Logo compact={collapsed} />
        </div>
        <div className="px-3 pb-3">
          <WorkspaceSwitcher collapsed={collapsed} />
        </div>
        <div className="flex-1 overflow-y-auto px-3 pb-4">
          <SidebarNav collapsed={collapsed} />
        </div>
        <div className={cn('border-t p-3', collapsed && 'flex justify-center')}>
          <Button variant="ghost" size="sm" onClick={toggle} aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} className={cn(!collapsed && 'w-full justify-start')}>
            {collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
            {!collapsed && 'Collapse'}
          </Button>
        </div>
      </aside>

      <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
        <SheetContent side="left" aria-describedby={undefined}>
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          <div className="flex h-14 items-center px-4">
            <Logo />
          </div>
          <div className="px-3 pb-3">
            <WorkspaceSwitcher />
          </div>
          <div className="flex-1 overflow-y-auto px-3 pb-4">
            <SidebarNav onNavigate={() => setMobileOpen(false)} />
          </div>
        </SheetContent>
      </Sheet>

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar onOpenSearch={() => setSearchOpen(true)} onOpenMobileNav={() => setMobileOpen(true)} />
        <VerifyEmailBanner />
        <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 lg:py-8">
          <Outlet />
        </main>
      </div>
      <CommandPalette open={searchOpen} onOpenChange={setSearchOpen} />
    </div>
  )
}
