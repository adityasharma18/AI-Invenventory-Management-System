import { useEffect, useRef } from "react";

// Cloudflare Turnstile CAPTCHA. Set VITE_TURNSTILE_SITE_KEY to turn it on;
// without it this renders nothing and the sign-up form works as before.
// (Callers check the same env var to know whether a token is required.)
const SITE_KEY = import.meta.env.VITE_TURNSTILE_SITE_KEY;
const SCRIPT_URL = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";

let scriptPromise = null;
function loadScript() {
  if (window.turnstile) return Promise.resolve();
  if (!scriptPromise) {
    scriptPromise = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = SCRIPT_URL;
      s.async = true;
      s.onload = resolve;
      s.onerror = () => { scriptPromise = null; reject(new Error("Turnstile failed to load")); };
      document.head.appendChild(s);
    });
  }
  return scriptPromise;
}

/**
 * onToken(token) is called with a token when the check passes, and with "" when it
 * expires or fails. Change `resetKey` to get a fresh widget (tokens are single-use).
 */
export default function Turnstile({ onToken, onLoadError, resetKey = 0 }) {
  const box      = useRef(null);
  const widgetId = useRef(null);
  const cb       = useRef({ onToken, onLoadError });

  // keep the latest callbacks without re-rendering the widget
  useEffect(() => { cb.current = { onToken, onLoadError }; }, [onToken, onLoadError]);

  useEffect(() => {
    if (!SITE_KEY) return;
    let cancelled = false;
    cb.current.onToken("");

    loadScript()
      .then(() => {
        if (cancelled || !box.current) return;
        widgetId.current = window.turnstile.render(box.current, {
          sitekey: SITE_KEY,
          theme: "dark",
          callback:           (t) => cb.current.onToken(t),
          "expired-callback": ()  => cb.current.onToken(""),
          "error-callback":   ()  => cb.current.onToken(""),
        });
      })
      .catch(() => cb.current.onLoadError?.());

    return () => {
      cancelled = true;
      if (widgetId.current != null && window.turnstile) window.turnstile.remove(widgetId.current);
      widgetId.current = null;
    };
  }, [resetKey]);

  if (!SITE_KEY) return null;
  return <div ref={box} style={{ minHeight: "65px", display: "flex", justifyContent: "center" }} />;
}
