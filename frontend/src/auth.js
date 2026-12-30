import { createContext, useContext } from "react";
import Cookies from "js-cookie";
import { jwtDecode } from "jwt-decode";
import { TOKEN_COOKIE } from "./api";

export const ROLES = { DOCTOR: 0, MANAGER: 1, ADMIN: 2 };

export const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

export const readUser = () => {
  const token = Cookies.get(TOKEN_COOKIE);
  if (!token) return null;
  try {
    const { doctor_id, role, exp } = jwtDecode(token);
    return exp > Date.now() / 1000 ? { doctorId: doctor_id, role } : null;
  } catch {
    return null;
  }
};
