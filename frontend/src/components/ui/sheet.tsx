import * as React from 'react'
import { Dialog as D } from 'radix-ui'
import { cn } from '@/lib/utils'

const Sheet = D.Root
const SheetTrigger = D.Trigger
const SheetClose = D.Close
const SheetTitle = D.Title

function SheetContent({ className, side = 'left', ...props }: React.ComponentProps<typeof D.Content> & { side?: 'left' | 'right' }) {
  return (
    <D.Portal>
      <D.Overlay className="fixed inset-0 z-50 bg-slate-950/40" />
      <D.Content
        className={cn(
          'fixed inset-y-0 z-50 flex w-72 max-w-[85vw] flex-col bg-sidebar shadow-pop data-[state=open]:animate-in',
          side === 'left' ? 'left-0 border-r' : 'right-0 border-l',
          className,
        )}
        {...props}
      />
    </D.Portal>
  )
}

export { Sheet, SheetTrigger, SheetClose, SheetContent, SheetTitle }
