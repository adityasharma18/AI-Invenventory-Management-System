import { createContext, useContext, useState } from "react";
import { readSession, saveSession, clearSession } from "../services/session";

export const AuthContext = createContext();

export const useAuth = () => useContext(AuthContext);

export const AuthProvider = ({ children }) => {
  // read the saved login synchronously so a page reload doesn't briefly look
  // logged-out (which made ProtectedRoute bounce to /login)
  const [user, setUser] = useState(readSession);

  const login = (data, remember = false) => {
    saveSession(data, remember);
    setUser(readSession() || data);
  };

  const logout = () => {
    clearSession();
    setUser(null);
  };

  const hasRole = (...roles) =>
    roles.map(r => r.toLowerCase()).includes((user?.role || "").toLowerCase());

  return (
    <AuthContext.Provider value={{ user, login, logout, hasRole }}>
      {children}
    </AuthContext.Provider>
  );
};
