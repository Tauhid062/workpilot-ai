/** IANA time zones the browser knows, with a short fallback list for older engines. */
export function timeZones(): string[] {
  const intl = Intl as typeof Intl & { supportedValuesOf?: (k: string) => string[] }
  const list = intl.supportedValuesOf?.('timeZone') ?? ['UTC', 'Asia/Dhaka', 'Asia/Kolkata', 'Europe/London', 'Europe/Berlin', 'America/New_York', 'America/Los_Angeles']
  return list.includes('UTC') ? list : ['UTC', ...list]
}
