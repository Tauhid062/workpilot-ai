import { Compass } from 'lucide-react'
import { Link } from 'react-router'
import { Logo } from '@/components/app/logo'
import { Button } from '@/components/ui/button'

export function NotFoundPage() {
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-6 px-6 text-center">
      <Logo />
      <div className="flex size-12 items-center justify-center rounded-xl bg-primary-soft text-primary-soft-foreground">
        <Compass className="size-6" />
      </div>
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">This page doesn't exist</h1>
        <p className="mt-1 text-muted-foreground">The link may be old, or the page moved.</p>
      </div>
      <Button asChild>
        <Link to="/app">Go to dashboard</Link>
      </Button>
    </div>
  )
}
