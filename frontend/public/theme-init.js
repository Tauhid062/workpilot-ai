// Apply the saved theme before first paint so dark mode doesn't flash.
// A file rather than an inline script so the Content-Security-Policy can stay script-src 'self'.
try {
  var p = JSON.parse(localStorage.getItem('wp.theme') || '{}').state?.preference || 'system'
  var dark = p === 'dark' || (p === 'system' && matchMedia('(prefers-color-scheme: dark)').matches)
  if (dark) document.documentElement.classList.add('dark')
} catch (e) {}
