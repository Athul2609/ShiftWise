import { useState } from "react";
import { api } from "../api";
import { API_BASE_URL } from "../config";
import { useFeedback } from "../feedback";
import { Button, Input, Modal } from "./ui";

const linkStyle = "block text-center px-4 py-2 rounded-lg font-medium border border-line text-brand hover:bg-brand-soft";

export default function CalendarLink() {
  const { run, confirm } = useFeedback();
  const [token, setToken] = useState(null); // while the dialog is open
  const [copied, setCopied] = useState(false);

  const show = () => run(async () => {
    const existing = (await api("calendar/")).token;
    return existing ? { token: existing } : api("calendar/", { method: "POST" });
  }, { done: (data) => { setToken(data.token); setCopied(false); } });

  const turnOff = async () => {
    const text = "Your shifts will stop updating in any calendar using this link. You can make a new link at any time.";
    if (await confirm({ title: "Turn off this link?", text, action: "Turn off", danger: true })) {
      run(() => api("calendar/", { method: "DELETE" }), { success: "The link no longer works.", done: () => setToken(null) });
    }
  };

  const url = `${API_BASE_URL}/api/calendar/${token}.ics`;
  const subscribe = url.replace(/^https?:/, "webcal:");
  const copy = () => run(async () => {
    try {
      await navigator.clipboard.writeText(url);
    } catch {
      throw new Error("Couldn't copy the link. Select it and copy it yourself.");
    }
  }, { done: () => setCopied(true) });

  return (
    <>
      <Button small variant="light" onClick={show}>Add to calendar</Button>
      {token && (
        <Modal
          title="Shifts in your calendar" onClose={() => setToken(null)}
          actions={<><Button variant="quiet" onClick={turnOff}>Turn off link</Button><Button onClick={() => setToken(null)}>Close</Button></>}
        >
          <p className="text-muted">Your published shifts will show in your own calendar and update when the roster changes.</p>
          <div className="my-4 grid sm:grid-cols-2 gap-2">
            <a className={linkStyle} href={subscribe}>Apple or Outlook</a>
            <a className={linkStyle} target="_blank" rel="noreferrer" href={`https://calendar.google.com/calendar/r?cid=${encodeURIComponent(subscribe)}`}>Google Calendar</a>
          </div>
          <div className="flex gap-2">
            <Input readOnly aria-label="Calendar link" className="min-w-0 flex-1 text-sm" value={url} onFocus={(e) => e.target.select()} />
            <Button variant="light" onClick={copy}>{copied ? "Copied" : "Copy"}</Button>
          </div>
          <p className="mt-3 text-sm text-muted">
            Keep this link to yourself: anyone who has it can see your shifts. Calendar apps can take up to a day to pick up changes, so check here for last-minute ones.
          </p>
        </Modal>
      )}
    </>
  );
}
