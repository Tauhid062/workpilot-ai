import { Toaster as Sonner, type ToasterProps } from 'sonner'
import { useThemeStore } from '@/store/theme'

function Toaster(props: ToasterProps) {
  const theme = useThemeStore((s) => s.resolved)
  return (
    <Sonner
      theme={theme}
      position="bottom-right"
      richColors
      closeButton
      toastOptions={{ classNames: { toast: 'font-sans text-sm' } }}
      {...props}
    />
  )
}

export { Toaster }
