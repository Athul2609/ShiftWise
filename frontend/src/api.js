import Cookies from "js-cookie";
import { API_BASE_URL } from "./config";

export const TOKEN_COOKIE = "jwt";

export class ApiError extends Error {
  constructor(message, status, issues) {
    super(message);
    this.status = status;
    this.issues = issues; // set when a roster was refused for breaking rules
  }
}

// Django REST Framework errors are either {detail} or {field: [messages]}
const errorMessage = (data) => {
  if (!data || typeof data !== "object") return "Something went wrong. Please try again.";
  if (data.detail) return Array.isArray(data.detail) ? data.detail.join(" ") : String(data.detail);
  const messages = Object.entries(data).map(([field, value]) => {
    const text = [value].flat().map((v) => (typeof v === "object" ? errorMessage(v) : v)).join(" ");
    return field === "non_field_errors" || /^\d+$/.test(field) ? text : `${field.replace(/_/g, " ")}: ${text}`;
  });
  return messages.filter(Boolean).join(" ") || "Something went wrong. Please try again.";
};

// The app sets this so an expired session sends people back to the login page
let onSignedOut = () => {};
export const setSignedOutHandler = (handler) => {
  onSignedOut = handler;
};

export const api = async (path, { method = "GET", body } = {}) => {
  const token = Cookies.get(TOKEN_COOKIE);
  let response;
  try {
    response = await fetch(`${API_BASE_URL}/api/${path}`, {
      method,
      headers: {
        ...(body !== undefined && { "Content-Type": "application/json" }),
        ...(token && { Authorization: `Bearer ${token}` }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Could not reach the server. Check your connection and try again.");
  }
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && token) onSignedOut();
    throw new ApiError(errorMessage(data), response.status, data?.issues);
  }
  return data;
};
