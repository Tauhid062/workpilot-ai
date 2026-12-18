import * as React from 'react'
import { Tooltip as T } from 'radix-ui'
import { cn } from '@/lib/utils'

const TooltipProvider = T.Provider
const Tooltip = T.Root
const TooltipTrigger = T.Trigger

function TooltipContent({ className, sideOffset = 6, ...props }: React.ComponentProps<typeof T.Content>) {
  return (
    <T.Portal>
      <T.Content
        sideOffset={sideOffset}
        className={cn('z-50 rounded-md bg-slate-900 px-2 py-1 text-xs text-white shadow-pop data-[state=delayed-open]:animate-in dark:bg-slate-700', className)}
        {...props}
      />
    </T.Portal>
  )
}

export { TooltipProvider, Tooltip, TooltipTrigger, TooltipContent }
