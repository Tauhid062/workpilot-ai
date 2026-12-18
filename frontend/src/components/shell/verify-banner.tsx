import { MailWarning } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { authApi } from '@/features/auth/api'
import { errorMessage } from '@/lib/errors'
import { useAuthStore } from '@/store/auth'

export function VerifyEmailBanner() {
  const user = useAuthStore((s) => s.user)
  const [busy, setBusy] = useState(false)
  if (!user || user.is_email_verified) return null
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b bg-warning-soft px-4 py-2 text-[13px] sm:px-6">
      <MailWarning className="size-4 text-warning" />
      <span className="flex-1">
        Confirm your email to invite teammates. We sent a link to <strong className="font-medium">{user.email}</strong>.
      </span>
      <Button
        size="sm"
        variant="ghost"
        loading={busy}
        onClick={async () => {
          setBusy(true)
          try {
            await authApi.resendVerification()
            toast.success('We sent a new confirmation link.')
          } catch (e) {
            toast.error(errorMessage(e))
          } finally {
            setBusy(false)
          }
        }}
      >
        Resend link
      </Button>
    </div>
  )
}
