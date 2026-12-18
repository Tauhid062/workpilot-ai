import * as React from 'react'
import { Command as C } from 'cmdk'
import { Search } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from './dialog'

function Command({ className, ...props }: React.ComponentProps<typeof C>) {
  return <C className={cn('flex h-full w-full flex-col overflow-hidden rounded-xl bg-elevated text-popover-foreground', className)} {...props} />
}

function CommandDialog({ children, open, onOpenChange }: { children: React.ReactNode; open: boolean; onOpenChange: (o: boolean) => void }) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent hideClose className="max-w-xl overflow-hidden p-0 top-[20%] translate-y-0">
        <DialogTitle className="sr-only">Command palette</DialogTitle>
        <DialogDescription className="sr-only">Search pages and actions</DialogDescription>
        <Command className="[&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:py-2 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:text-muted-foreground">
          {children}
        </Command>
      </DialogContent>
    </Dialog>
  )
}

function CommandInput({ className, ...props }: React.ComponentProps<typeof C.Input>) {
  return (
    <div className="flex items-center gap-2 border-b px-4">
      <Search className="size-4 text-muted-foreground" />
      <C.Input className={cn('flex h-12 w-full bg-transparent text-sm outline-none placeholder:text-muted-foreground', className)} {...props} />
    </div>
  )
}

const CommandList = ({ className, ...props }: React.ComponentProps<typeof C.List>) => (
  <C.List className={cn('max-h-[360px] overflow-y-auto p-2', className)} {...props} />
)
const CommandEmpty = (props: React.ComponentProps<typeof C.Empty>) => (
  <C.Empty className="py-8 text-center text-sm text-muted-foreground" {...props} />
)
const CommandGroup = (props: React.ComponentProps<typeof C.Group>) => <C.Group {...props} />
const CommandItem = ({ className, ...props }: React.ComponentProps<typeof C.Item>) => (
  <C.Item
    className={cn(
      'flex cursor-pointer items-center gap-3 rounded-md px-3 py-2 text-sm outline-none data-[selected=true]:bg-accent data-[disabled=true]:opacity-50 [&_svg]:size-4 [&_svg]:text-muted-foreground',
      className,
    )}
    {...props}
  />
)

export { Command, CommandDialog, CommandInput, CommandList, CommandEmpty, CommandGroup, CommandItem }
