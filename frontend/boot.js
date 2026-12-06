// Boot script - initializes the app.
// app.js exposes init via window.app (IIFE pattern).

document.addEventListener("DOMContentLoaded", () => {
  const root = document.getElementById("root");
  if (window.app && typeof window.app.init === "function") {
    window.app.init();
  } else {
    console.error(
      "app.init not found - a frontend module probably failed to load. " +
        "Open the app at http://localhost:8000 and check the browser console."
    );
    if (root) {
      root.innerHTML = `
        <div class="alert alert-error" style="max-width:700px;margin:2rem auto;">
          Frontend failed to load. Open the app at
          <strong>http://localhost:8000</strong> (not the index.html file),
          then hard-refresh with <strong>Ctrl+F5</strong>.
          Check the browser console (F12) for the exact error.
        </div>`;
    }
  }
});
