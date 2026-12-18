import { toast } from 'sonner'
import type { FieldValues, Path, UseFormSetError } from 'react-hook-form'
import { ApiError } from '@/services/api'

/** Show a backend error: field errors go onto the form, the rest into a toast. */
export function handleFormError<T extends FieldValues>(error: unknown, setError?: UseFormSetError<T>, fields: string[] = []) {
  if (error instanceof ApiError) {
    const fieldErrors = error.fieldErrors()
    let placed = false
    if (setError) {
      for (const [field, message] of Object.entries(fieldErrors)) {
        if (fields.includes(field)) {
          setError(field as Path<T>, { message })
          placed = true
        }
      }
    }
    if (!placed) toast.error(error.message)
    return
  }
  toast.error('Something went wrong. Please try again.')
}

export function errorMessage(error: unknown) {
  return error instanceof ApiError ? error.message : 'Something went wrong. Please try again.'
}
