/** "1234.5" + "USD" → "$1,234.50". Unknown currency codes fall back to "1,234.50 XYZ". */
export function formatMoney(amount: string | number | null | undefined, currency: string) {
  const n = Number(amount ?? 0)
  try {
    return new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(n)
  } catch {
    return `${n.toFixed(2)} ${currency}`
  }
}
