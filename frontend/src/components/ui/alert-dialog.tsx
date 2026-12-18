import * as React from 'react'
import { AlertDialog as A } from 'radix-ui'
import { cn } from '@/lib/utils'
import { buttonVariants } from './button'

const AlertDialog = A.Root
const AlertDialogTrigger = A.Trigger

function AlertDialogContent({ className, ...props }: React.ComponentProps<typeof A.Content>) {
  return (
    <A.Portal>
      <A.Overlay className="fixed inset-0 z-50 bg-slate-950/40 backdrop-blur-[2px]" />
      <A.Content
        className={cn(
          'fixed top-1/2 left-1/2 z-50 grid w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 gap-4 rounded-xl border bg-elevated p-6 shadow-pop data-[state=open]:animate-in',
          className,
        )}
        {...props}
      />
    </A.Portal>
  )
}

const AlertDialogHeader = ({ className, ...props }: React.ComponentProps<'div'>) => (
  <div className={cn('flex flex-col gap-1.5', className)} {...props} />
)
const AlertDialogFooter = ({ className, ...props }: React.ComponentProps<'div'>) => (
  <div className={cn('flex flex-col-reverse gap-2 sm:flex-row sm:justify-end', className)} {...props} />
)
const AlertDialogTitle = ({ className, ...props }: React.ComponentProps<typeof A.Title>) => (
  <A.Title className={cn('text-base font-semibold', className)} {...props} />
)
const AlertDialogDescription = ({ className, ...props }: React.ComponentProps<typeof A.Description>) => (
  <A.Description className={cn('text-sm text-muted-foreground', className)} {...props} />
)
const AlertDialogAction = ({ className, ...props }: React.ComponentProps<typeof A.Action>) => (
  <A.Action className={cn(buttonVariants(), className)} {...props} />
)
const AlertDialogCancel = ({ className, ...props }: React.ComponentProps<typeof A.Cancel>) => (
  <A.Cancel className={cn(buttonVariants({ variant: 'outline' }), className)} {...props} />
)

export {
  AlertDialog,
  AlertDialogTrigger,
  AlertDialogContent,
  AlertDialogHeader,
  AlertDialogFooter,
  AlertDialogTitle,
  AlertDialogDescription,
  AlertDialogAction,
  AlertDialogCancel,
}
