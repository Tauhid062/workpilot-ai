import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { z } from 'zod'
import { FormField } from '@/components/app/form-field'
import { PageHeader } from '@/components/app/page-header'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardFooter } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useCreateWorkspace } from '@/features/workspace/api'
import { handleFormError } from '@/lib/errors'

const schema = z.object({
  name: z.string().trim().min(2, { error: 'Use at least 2 characters.' }).max(120),
  kind: z.enum(['company', 'freelancer']),
})
type Values = z.infer<typeof schema>

export function NewWorkspacePage() {
  const create = useCreateWorkspace()
  const navigate = useNavigate()
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { name: '', kind: 'company' } })

  const onSubmit = form.handleSubmit((values) =>
    create.mutate(values, {
      onSuccess: (w) => {
        toast.success(`${w.organization.name} is ready.`)
        navigate('/app')
      },
      onError: (e) => handleFormError(e, form.setError, ['name', 'kind']),
    }),
  )

  return (
    <div className="mx-auto max-w-xl">
      <PageHeader title="New workspace" description="A workspace holds its own team, clients and projects." />
      <Card>
        <form onSubmit={onSubmit} noValidate>
          <CardContent className="space-y-4 pt-6">
            <FormField id="ws-name" label="Name" error={form.formState.errors.name?.message}>
              <Input id="ws-name" autoFocus placeholder="Northwind Digital" {...form.register('name')} />
            </FormField>
            <FormField id="ws-kind" label="Type" hint="Freelancer workspaces are for one person working with clients.">
              <Select value={form.watch('kind')} onValueChange={(v) => form.setValue('kind', v as Values['kind'])}>
                <SelectTrigger id="ws-kind">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="company">Company or agency</SelectItem>
                  <SelectItem value="freelancer">Freelancer</SelectItem>
                </SelectContent>
              </Select>
            </FormField>
          </CardContent>
          <CardFooter className="justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => navigate(-1)}>
              Cancel
            </Button>
            <Button type="submit" loading={create.isPending}>
              Create workspace
            </Button>
          </CardFooter>
        </form>
      </Card>
    </div>
  )
}
