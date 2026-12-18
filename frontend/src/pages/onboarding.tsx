import { useQueryClient } from '@tanstack/react-query'
import { AnimatePresence, motion } from 'framer-motion'
import { ArrowLeft, ArrowRight, Briefcase, Building2, Check, Handshake, UserRound, type LucideIcon } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { Logo } from '@/components/app/logo'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { authApi, useLogout } from '@/features/auth/api'
import { workspaceKeys } from '@/features/workspace/api'
import { errorMessage } from '@/lib/errors'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'
import { useWorkspaceStore } from '@/store/workspace'
import type { AccountType } from '@/types/api'

const ACCOUNT_TYPES: { value: AccountType; title: string; text: string; icon: LucideIcon }[] = [
  { value: 'freelancer', title: 'Freelancer', text: 'I work with my own clients and projects.', icon: UserRound },
  { value: 'company_owner', title: 'Company owner', text: 'I run a team, agency or software company.', icon: Building2 },
  { value: 'employee', title: 'Team member', text: "I'm joining my company's workspace.", icon: Briefcase },
  { value: 'client', title: 'Client', text: "I'm working with a team on WorkPilot.", icon: Handshake },
]

const WORK_TYPES = ['Software development', 'Web & mobile apps', 'Design & branding', 'Marketing & content', 'IT services', 'Consulting']
const TEAM_SIZES = [
  { value: 'solo', label: 'Just me' },
  { value: '2-10', label: '2–10' },
  { value: '11-50', label: '11–50' },
  { value: '51-200', label: '51–200' },
  { value: '200+', label: '200+' },
]
const GOALS = [
  { value: 'deliver_faster', label: 'Deliver projects faster' },
  { value: 'automate_operations', label: 'Automate repetitive work' },
  { value: 'improve_client_communication', label: 'Communicate better with clients' },
  { value: 'track_team_workload', label: 'See team workload' },
  { value: 'get_paid_on_time', label: 'Get paid on time' },
  { value: 'plan_projects_with_ai', label: 'Plan projects with AI' },
]

function Choice({ selected, onClick, children, className }: { selected: boolean; onClick: () => void; children: React.ReactNode; className?: string }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={selected}
      className={cn(
        'relative cursor-pointer rounded-lg border bg-card text-left shadow-card transition outline-none hover:border-primary/40 focus-visible:ring-[3px] focus-visible:ring-ring/30',
        selected && 'border-primary ring-1 ring-primary',
        className,
      )}
    >
      {children}
      {selected && (
        <span className="absolute top-3 right-3 flex size-5 items-center justify-center rounded-full bg-primary text-primary-foreground">
          <Check className="size-3" strokeWidth={3} />
        </span>
      )}
    </button>
  )
}

export function OnboardingPage() {
  const user = useAuthStore((s) => s.user)!
  const setUser = useAuthStore((s) => s.setUser)
  const setActive = useWorkspaceStore((s) => s.setActiveOrg)
  const qc = useQueryClient()
  const navigate = useNavigate()
  const logout = useLogout()

  const [step, setStep] = useState(0)
  const [accountType, setAccountType] = useState<AccountType | null>(null)
  const [workType, setWorkType] = useState('')
  const [teamSize, setTeamSize] = useState('')
  const [goals, setGoals] = useState<string[]>([])
  const [orgName, setOrgName] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const createsWorkspace = accountType === 'freelancer' || accountType === 'company_owner'
  const steps = useMemo(
    () => ['type', 'work', ...(accountType === 'freelancer' ? [] : ['team']), 'goals', 'workspace'] as const,
    [accountType],
  )
  const current = steps[step]
  const firstName = user.full_name.split(' ')[0]

  const canContinue =
    (current === 'type' && !!accountType) ||
    (current === 'work' && !!workType.trim()) ||
    (current === 'team' && !!teamSize) ||
    (current === 'goals' && goals.length > 0) ||
    (current === 'workspace' && (accountType !== 'company_owner' || orgName.trim().length >= 2))

  async function finish() {
    setSubmitting(true)
    try {
      const res = await authApi.onboarding({
        account_type: accountType!,
        work_type: workType.trim(),
        team_size: accountType === 'freelancer' ? 'solo' : teamSize,
        goals,
        organization_name: createsWorkspace ? orgName.trim() : '',
      })
      setUser(res.user)
      if (res.organization_id) setActive(res.organization_id)
      await qc.invalidateQueries({ queryKey: workspaceKeys.all })
      toast.success(createsWorkspace ? 'Your workspace is ready.' : 'Your profile is set up.')
      navigate('/app', { replace: true })
    } catch (e) {
      toast.error(errorMessage(e))
    } finally {
      setSubmitting(false)
    }
  }

  const next = () => (step === steps.length - 1 ? finish() : setStep((s) => s + 1))

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex items-center justify-between px-6 py-5 sm:px-10">
        <Logo />
        <Button variant="ghost" size="sm" onClick={() => logout.mutate()}>
          Sign out
        </Button>
      </header>
      <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col px-6 pt-6 pb-16">
        <div className="mb-8 flex items-center gap-1.5" aria-label={`Step ${step + 1} of ${steps.length}`}>
          {steps.map((_, i) => (
            <span key={i} className={cn('h-1 flex-1 rounded-full transition-colors', i <= step ? 'bg-primary' : 'bg-muted')} />
          ))}
        </div>

        <AnimatePresence mode="wait">
          <motion.section
            key={current}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.18 }}
          >
            {current === 'type' && (
              <>
                <h1 className="text-2xl font-semibold tracking-tight">Welcome, {firstName}. How will you use WorkPilot?</h1>
                <p className="mt-1.5 text-muted-foreground">We'll set up your workspace to match.</p>
                <div className="mt-8 grid gap-3 sm:grid-cols-2">
                  {ACCOUNT_TYPES.map(({ value, title, text, icon: Icon }) => (
                    <Choice key={value} selected={accountType === value} onClick={() => setAccountType(value)} className="p-4">
                      <Icon className="mb-3 size-5 text-primary" />
                      <p className="font-medium">{title}</p>
                      <p className="mt-0.5 text-[13px] text-muted-foreground">{text}</p>
                    </Choice>
                  ))}
                </div>
              </>
            )}

            {current === 'work' && (
              <>
                <h1 className="text-2xl font-semibold tracking-tight">What kind of work do you manage?</h1>
                <p className="mt-1.5 text-muted-foreground">Pick one or type your own.</p>
                <div className="mt-8 flex flex-wrap gap-2">
                  {WORK_TYPES.map((w) => (
                    <button
                      key={w}
                      type="button"
                      onClick={() => setWorkType(w)}
                      aria-pressed={workType === w}
                      className={cn(
                        'cursor-pointer rounded-full border bg-card px-3.5 py-1.5 text-[13px] transition hover:border-primary/40',
                        workType === w && 'border-primary bg-primary-soft text-primary-soft-foreground',
                      )}
                    >
                      {w}
                    </button>
                  ))}
                </div>
                <div className="mt-5 grid gap-1.5">
                  <Label htmlFor="work-type">Or describe it</Label>
                  <Input id="work-type" value={workType} maxLength={120} onChange={(e) => setWorkType(e.target.value)} placeholder="e.g. Shopify stores for retail brands" />
                </div>
              </>
            )}

            {current === 'team' && (
              <>
                <h1 className="text-2xl font-semibold tracking-tight">How large is your team?</h1>
                <p className="mt-1.5 text-muted-foreground">This helps us size dashboards and suggestions.</p>
                <div className="mt-8 grid grid-cols-2 gap-3 sm:grid-cols-5">
                  {TEAM_SIZES.map((t) => (
                    <Choice key={t.value} selected={teamSize === t.value} onClick={() => setTeamSize(t.value)} className="px-4 py-5 text-center">
                      <span className="font-medium">{t.label}</span>
                    </Choice>
                  ))}
                </div>
              </>
            )}

            {current === 'goals' && (
              <>
                <h1 className="text-2xl font-semibold tracking-tight">What do you want WorkPilot to help with?</h1>
                <p className="mt-1.5 text-muted-foreground">Choose all that apply.</p>
                <div className="mt-8 grid gap-3 sm:grid-cols-2">
                  {GOALS.map((g) => {
                    const on = goals.includes(g.value)
                    return (
                      <Choice
                        key={g.value}
                        selected={on}
                        onClick={() => setGoals((cur) => (on ? cur.filter((x) => x !== g.value) : [...cur, g.value]))}
                        className="px-4 py-3.5 pr-10"
                      >
                        <span className="text-sm font-medium">{g.label}</span>
                      </Choice>
                    )
                  })}
                </div>
              </>
            )}

            {current === 'workspace' && (
              <>
                {createsWorkspace ? (
                  <>
                    <h1 className="text-2xl font-semibold tracking-tight">
                      {accountType === 'company_owner' ? 'Name your company workspace' : 'Name your workspace'}
                    </h1>
                    <p className="mt-1.5 text-muted-foreground">You can change this later in settings.</p>
                    <div className="mt-8 grid gap-1.5">
                      <Label htmlFor="org-name">Workspace name</Label>
                      <Input
                        id="org-name"
                        autoFocus
                        value={orgName}
                        maxLength={120}
                        onChange={(e) => setOrgName(e.target.value)}
                        placeholder={accountType === 'company_owner' ? 'Northwind Digital' : `${firstName}'s Studio`}
                      />
                      {accountType === 'freelancer' && (
                        <p className="text-xs text-muted-foreground">Leave empty and we'll call it “{firstName}'s workspace”.</p>
                      )}
                    </div>
                  </>
                ) : (
                  <>
                    <h1 className="text-2xl font-semibold tracking-tight">You'll join your team's workspace</h1>
                    <p className="mt-1.5 text-muted-foreground">
                      {accountType === 'client'
                        ? 'The team you work with invites you by email. Once you accept, your projects show up here.'
                        : 'Your company owner or project manager invites you by email. Pending invitations appear on the next screen.'}
                    </p>
                  </>
                )}
              </>
            )}
          </motion.section>
        </AnimatePresence>

        <div className="mt-10 flex items-center justify-between">
          <Button variant="ghost" onClick={() => setStep((s) => s - 1)} disabled={step === 0 || submitting}>
            <ArrowLeft /> Back
          </Button>
          <Button onClick={next} disabled={!canContinue} loading={submitting}>
            {step === steps.length - 1 ? (createsWorkspace ? 'Create workspace' : 'Finish') : 'Continue'}
            {step < steps.length - 1 && <ArrowRight />}
          </Button>
        </div>
      </main>
    </div>
  )
}
