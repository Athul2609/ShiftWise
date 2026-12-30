import { useState } from "react";
import { Navigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { Logo } from "../components/icons";
import { Button, Field, Input } from "../components/ui";

export default function LoginPage() {
  const { user, login } = useAuth();
  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [remember, setRemember] = useState(false);
  const [otpSent, setOtpSent] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  const attempt = async (action) => {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const sendOtp = () => attempt(async () => {
    const data = await api("send-otp/", { method: "POST", body: { email } });
    setMessage(data.message);
    setOtpSent(true);
  });

  const submit = (event) => {
    event.preventDefault();
    if (!otpSent) return sendOtp();
    return attempt(async () => login((await api("verify-otp/", { method: "POST", body: { email, otp, remember } })).token, remember));
  };

  return (
    <main className="min-h-screen flex flex-col items-center justify-center gap-6 p-4">
      <div className="text-center">
        <h1 className="text-4xl"><Logo /></h1>
        <p className="text-muted mt-1">Rosters, time off and shift swaps for your team</p>
      </div>
      <form onSubmit={submit} className="w-full max-w-sm p-6 rounded-xl bg-white border border-line space-y-4">
        <Field label="Email">
          <Input type="email" required autoFocus autoComplete="email" value={email} onChange={(e) => { setEmail(e.target.value); setOtpSent(false); setMessage(""); }} />
        </Field>
        {otpSent && (
          <Field label="6-digit code">
            <Input
              required autoFocus inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6}
              className="text-xl tracking-[0.4em]" value={otp} onChange={(e) => setOtp(e.target.value.replace(/\D/g, ""))}
            />
          </Field>
        )}
        {otpSent && (
          <label className="flex items-start gap-3 cursor-pointer">
            <input type="checkbox" aria-label="Keep me signed in" className="mt-1 w-4 h-4 accent-brand" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
            <span>Keep me signed in<span className="block text-sm text-muted">For 30 days. Only on your own phone or computer.</span></span>
          </label>
        )}
        {message && !error && <p className="text-sm text-muted">{message}</p>}
        {error && <p role="alert" className="text-sm text-bad-ink">{error}</p>}
        <Button type="submit" disabled={busy} className="w-full">
          {busy ? "Please wait..." : otpSent ? "Sign in" : "Email me a code"}
        </Button>
        {otpSent && <Button variant="quiet" disabled={busy} onClick={sendOtp} className="w-full">Send a new code</Button>}
      </form>
    </main>
  );
}
