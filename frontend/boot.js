// Boot script - initializes the app
// app.js exposes init via window.app.init (IIFE pattern)

// Wait for DOM and i18n to be ready
document.addEventListener('DOMContentLoaded', () => {
  // i18n is loaded as module, so it should be ready
  // app.js sets window.app = { init } at the end
  if (window.app && typeof window.app.init === 'function') {
    window.app.init();
  } else {
    console.error('app.init not found');
  }
});