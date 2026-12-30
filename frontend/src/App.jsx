import { useCallback, useEffect, useMemo, useState } from "react";
import Cookies from "js-cookie";
import { jwtDecode } from "jwt-decode";
import { BrowserRouter as Router, Navigate, Route, Routes } from "react-router-dom";

import { setSignedOutHandler, TOKEN_COOKIE } from "./api";
import { AuthContext, readUser, ROLES, useAuth } from "./auth";
import FeedbackProvider from "./components/FeedbackProvider";
import Navbar from "./components/Navbar";
import Admin from "./pages/Admin";
import HomePage from "./pages/HomePage";
import LoginPage from "./pages/LoginPage";
import ManageTeam from "./pages/ManageTeam";
import RequestPage from "./pages/RequestPage";
import SwapsPage from "./pages/SwapsPage";

const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(readUser);

  const login = useCallback((token, remember) => {
    // Without an expiry the cookie goes when the browser closes
    const expires = remember ? new Date(jwtDecode(token).exp * 1000) : undefined;
    Cookies.set(TOKEN_COOKIE, token, { expires, sameSite: "strict", secure: window.location.protocol === "https:" });
    setUser(readUser());
  }, []);
  const logout = useCallback(() => {
    Cookies.remove(TOKEN_COOKIE);
    setUser(null);
  }, []);
  useEffect(() => setSignedOutHandler(logout), [logout]);

  const value = useMemo(() => ({ user, login, logout }), [user, login, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};
// Hides pages people can't use. The server checks every request as well.
const Protected = ({ children, minRole = ROLES.DOCTOR }) => {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (user.role < minRole) return <Navigate to="/" replace />;
  return children;
};
export default function App() {
  return (
    <AuthProvider>
      <FeedbackProvider>
        <Router>
          <Navbar />
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/" element={<Protected><HomePage /></Protected>} />
            <Route path="/request" element={<Protected><RequestPage /></Protected>} />
            <Route path="/swaps" element={<Protected><SwapsPage /></Protected>} />
            <Route path="/manage-team" element={<Protected minRole={ROLES.MANAGER}><ManageTeam /></Protected>} />
            <Route path="/admin" element={<Protected minRole={ROLES.ADMIN}><Admin /></Protected>} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Router>
      </FeedbackProvider>
    </AuthProvider>
  );
}
