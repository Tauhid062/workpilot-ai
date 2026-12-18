/** Leave the app for an outside page (GitHub sign-in, Stripe Checkout). Its own module so tests can stub it. */
export function redirectTo(url: string) {
  window.location.assign(url)
}
