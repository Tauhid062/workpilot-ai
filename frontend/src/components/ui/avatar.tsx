import * as React from 'react'
import { Avatar as AvatarPrimitive } from 'radix-ui'
import { cn, initials } from '@/lib/utils'

const palette = ['bg-indigo-500', 'bg-sky-500', 'bg-emerald-500', 'bg-amber-500', 'bg-rose-500', 'bg-violet-500', 'bg-teal-500']

function colorFor(seed: string) {
  let h = 0
  for (let i = 0; i < seed.length; i++) h = (h * 31 + seed.charCodeAt(i)) >>> 0
  return palette[h % palette.length]
}

interface UserAvatarProps extends React.ComponentProps<typeof AvatarPrimitive.Root> {
  name: string
  src?: string
}

function UserAvatar({ name, src, className, ...props }: UserAvatarProps) {
  return (
    <AvatarPrimitive.Root
      className={cn('relative flex size-8 shrink-0 overflow-hidden rounded-full', className)}
      {...props}
    >
      {src ? <AvatarPrimitive.Image src={src} alt="" className="aspect-square size-full object-cover" /> : null}
      <AvatarPrimitive.Fallback
        className={cn('flex size-full items-center justify-center text-[11px] font-semibold text-white', colorFor(name))}
      >
        {initials(name)}
      </AvatarPrimitive.Fallback>
    </AvatarPrimitive.Root>
  )
}

export { UserAvatar }
