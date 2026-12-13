// One place that stores the logged-in user.
// "Remember me"  -> localStorage   (survives closing the browser, 7-day token)
// otherwise      -> sessionStorage (survives reloads, cleared when the tab closes)

const KEYS = ["user", "token"];

const parse = (raw) => {
  try { return raw ? JSON.parse(raw) : null; }
  catch { return null; }
};

// true if the JWT's exp claim is in the past (or the token can't be read)
const isExpired = (token) => {
  try {
    const payload = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const { exp } = JSON.parse(atob(payload));
    return typeof exp === "number" && exp * 1000 <= Date.now();
  } catch {
    return true;
  }
};

export const clearSession = () => {
  KEYS.forEach(k => { localStorage.removeItem(k); sessionStorage.removeItem(k); });
};

export const saveSession = (data, remember) => {
  clearSession();
  const store = remember ? localStorage : sessionStorage;
  store.setItem("user", JSON.stringify(data));
  store.setItem("token", data.token);
};

// The saved user (with .token), or null if nobody is logged in or the login expired.
export const readSession = () => {
  const user  = parse(sessionStorage.getItem("user")) || parse(localStorage.getItem("user"));
  const token = sessionStorage.getItem("token") || localStorage.getItem("token") || user?.token;
  if (!user || !token || isExpired(token)) {
    if (user || token) clearSession();
    return null;
  }
  return { ...user, token };
};

export const getToken = () => readSession()?.token || null;
