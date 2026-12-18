import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { toast } from 'sonner'
import { api, API_BASE } from '@/services/api'
import type { NotificationPreference } from '@/types/finance'

const base = (orgId: string) => `/organizations/${orgId}/notifications`

export function useNotificationPreferences(orgId: string) {
  return useQuery({
    queryKey: ['notification-preferences', orgId],
    queryFn: () => api<NotificationPreference[]>(`${base(orgId)}/preferences/`),
  })
}

export function useSavePreferences(orgId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (preferences: Pick<NotificationPreference, 'kind' | 'in_app' | 'email'>[]) =>
      api<NotificationPreference[]>(`${base(orgId)}/preferences/`, { method: 'PUT', body: { preferences } }),
    onSuccess: (data) => qc.setQueryData(['notification-preferences', orgId], data),
  })
}

/** ws(s)://host/ws/notifications/ — same host as the API. */
export function socketUrl(ticket: string) {
  const apiUrl = new URL(API_BASE, window.location.href)
  const proto = apiUrl.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${apiUrl.host}/ws/notifications/?ticket=${encodeURIComponent(ticket)}`
}

interface PushMessage {
  type: 'ready' | 'notification'
  id?: string
  title?: string
  body?: string
  link?: string
}

/**
 * Live notifications over a websocket. The socket authenticates with a
 * one-time ticket from the API (the access token never goes in a URL).
 * If the socket can't connect, the bell still polls the unread count.
 */
export function useNotificationSocket(orgId: string | undefined, onOpenLink: (link: string) => void) {
  const qc = useQueryClient()
  useEffect(() => {
    if (!orgId || typeof WebSocket === 'undefined') return
    let socket: WebSocket | null = null
    let stopped = false
    let attempts = 0
    let timer: ReturnType<typeof setTimeout> | undefined

    const connect = async () => {
      let ticket: string
      try {
        ticket = (await api<{ ticket: string }>(`${base(orgId)}/socket-ticket/`, { method: 'POST' })).ticket
      } catch {
        return retry()
      }
      if (stopped) return
      socket = new WebSocket(socketUrl(ticket))
      socket.onopen = () => {
        attempts = 0
      }
      socket.onmessage = (event) => {
        let msg: PushMessage
        try {
          msg = JSON.parse(String(event.data))
        } catch {
          return
        }
        if (msg.type !== 'notification') return
        qc.invalidateQueries({ queryKey: ['notifications', orgId] })
        const link = msg.link
        toast(msg.title ?? 'New notification', {
          description: msg.body || undefined,
          action: link ? { label: 'Open', onClick: () => onOpenLink(link) } : undefined,
        })
      }
      socket.onclose = () => {
        socket = null
        if (!stopped) retry()
      }
    }
    const retry = () => {
      if (stopped || attempts >= 6) return
      attempts += 1
      timer = setTimeout(connect, Math.min(30_000, 1000 * 2 ** attempts))
    }

    connect()
    return () => {
      stopped = true
      if (timer) clearTimeout(timer)
      socket?.close()
    }
  }, [orgId, qc, onOpenLink])
}
