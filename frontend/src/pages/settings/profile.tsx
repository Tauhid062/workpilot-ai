import { zodResolver } from '@hookform/resolvers/zod'
import { Monitor, Moon, Sun } from 'lucide-react'
import { useMemo } from 'react'
import { useForm } from 'react-hook-form'
import { toast } from 'sonner'
import { z } from 'zod'
import { FormField } from '@/components/app/form-field'
import { PasswordInput } from '@/components/app/password-input'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useChangePassword, useUpdateProfile } from '@/features/auth/api'
import { passwordRule } from '@/features/auth/schemas'
import { handleFormError } from '@/lib/errors'
import { timeZones } from '@/lib/timezones'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'
import { useThemeStore, type ThemePref } from '@/store/theme'

const profileSchema = z.object({
  full_name: z.string().trim().min(1, { error: 'Enter your name.' }).max(150),
  job_title: z.string().trim().max(120),
  timezone: z.string().min(1),
})

const passwordSchema = z
  .object({
    current_password: z.string().min(1, { error: 'Enter your current password.' }),
    new_password: passwordRule,
    confirm: z.string(),
  })
  .refine((v) => v.new_password === v.confirm, { path: ['confirm'], error: "The passwords don't match." })

function ProfileForm() {
  const user = useAuthStore((s) => s.user)!
  const update = useUpdateProfile()
  const zones = useMemo(timeZones, [])
  const form = useForm<z.infer<typeof profileSchema>>({
    resolver: zodResolver(profileSchema),
    defaultValues: { full_name: user.full_name, job_title: user.job_title, timezone: user.timezone || 'UTC' },
  })
  const onSubmit = form.handleSubmit((v) =>
    update.mutate(v, {
      onSuccess: (u) => {
        form.reset({ full_name: u.full_name, job_title: u.job_title, timezone: u.timezone })
        toast.success('Profile saved.')
      },
      onError: (e) => handleFormError(e, form.setError, ['full_name', 'job_title', 'timezone']),
    }),
  )
  const e = form.formState.errors
  return (
    <Card>
      <CardHeader>
        <CardTitle>Profile</CardTitle>
        <CardDescription>How you appear to your team and clients.</CardDescription>
      </CardHeader>
      <form onSubmit={onSubmit} noValidate>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <FormField id="p-name" label="Full name" error={e.full_name?.message}>
            <Input id="p-name" autoComplete="name" {...form.register('full_name')} />
          </FormField>
          <FormField id="p-title" label="Job title" error={e.job_title?.message}>
            <Input id="p-title" placeholder="Product designer" {...form.register('job_title')} />
          </FormField>
          <FormField id="p-email" label="Email" hint="Your sign-in email can't be changed here yet.">
            <Input id="p-email" value={user.email} disabled readOnly />
          </FormField>
          <FormField id="p-tz" label="Time zone" error={e.timezone?.message}>
            <Select value={form.watch('timezone')} onValueChange={(v) => form.setValue('timezone', v, { shouldDirty: true })}>
              <SelectTrigger id="p-tz">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {zones.map((z) => (
                  <SelectItem key={z} value={z}>
                    {z.replaceAll('_', ' ')}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </FormField>
        </CardContent>
        <CardFooter className="justify-end">
          <Button type="submit" loading={update.isPending} disabled={!form.formState.isDirty}>
            Save changes
          </Button>
        </CardFooter>
      </form>
    </Card>
  )
}

function PasswordForm() {
  const change = useChangePassword()
  const form = useForm<z.infer<typeof passwordSchema>>({
    resolver: zodResolver(passwordSchema),
    defaultValues: { current_password: '', new_password: '', confirm: '' },
  })
  const onSubmit = form.handleSubmit((v) =>
    change.mutate(
      { current_password: v.current_password, new_password: v.new_password },
      {
        onSuccess: () => {
          form.reset()
          toast.success('Password changed. Other devices were signed out.')
        },
        onError: (err) => handleFormError(err, form.setError, ['current_password', 'new_password']),
      },
    ),
  )
  const e = form.formState.errors
  return (
    <Card>
      <CardHeader>
        <CardTitle>Password</CardTitle>
        <CardDescription>Changing it signs you out everywhere else.</CardDescription>
      </CardHeader>
      <form onSubmit={onSubmit} noValidate>
        <CardContent className="grid gap-4 sm:grid-cols-3">
          <FormField id="pw-current" label="Current password" error={e.current_password?.message}>
            <PasswordInput id="pw-current" autoComplete="current-password" {...form.register('current_password')} />
          </FormField>
          <FormField id="pw-new" label="New password" error={e.new_password?.message}>
            <PasswordInput id="pw-new" autoComplete="new-password" {...form.register('new_password')} />
          </FormField>
          <FormField id="pw-confirm" label="Confirm new password" error={e.confirm?.message}>
            <PasswordInput id="pw-confirm" autoComplete="new-password" {...form.register('confirm')} />
          </FormField>
        </CardContent>
        <CardFooter className="justify-end">
          <Button type="submit" loading={change.isPending}>
            Change password
          </Button>
        </CardFooter>
      </form>
    </Card>
  )
}

function AppearanceCard() {
  const { preference, setPreference } = useThemeStore()
  const options: { value: ThemePref; label: string; icon: typeof Sun }[] = [
    { value: 'light', label: 'Light', icon: Sun },
    { value: 'dark', label: 'Dark', icon: Moon },
    { value: 'system', label: 'System', icon: Monitor },
  ]
  return (
    <Card>
      <CardHeader>
        <CardTitle>Appearance</CardTitle>
        <CardDescription>Saved on this device.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-wrap gap-2">
        {options.map(({ value, label, icon: Icon }) => (
          <button
            key={value}
            type="button"
            aria-pressed={preference === value}
            onClick={() => setPreference(value)}
            className={cn(
              'flex cursor-pointer items-center gap-2 rounded-md border px-3 py-2 text-[13px] transition hover:border-primary/40',
              preference === value && 'border-primary bg-primary-soft text-primary-soft-foreground',
            )}
          >
            <Icon className="size-4" /> {label}
          </button>
        ))}
      </CardContent>
    </Card>
  )
}

export function ProfileSettingsPage() {
  return (
    <div className="space-y-6">
      <ProfileForm />
      <PasswordForm />
      <AppearanceCard />
    </div>
  )
}
