import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useFeedback } from "../feedback";
import { months } from "../utils/utils";
import { Button, Empty, IssueList, Section, Status } from "./ui";

export default function RequestReview({ onChange, onCount }) {
  const { run, confirm } = useFeedback();
  const [requests, setRequests] = useState([]);

  const load = useCallback(() => run(async () => setRequests(await api("off-requests/?everyone=true"))), [run]);
  useEffect(() => { load(); }, [load]);

  const done = () => { load(); onChange?.(); };
  const review = (r, status) =>
    run(() => api(`off-requests/${r.id}/review/`, { method: "POST", body: { status } }), { warning: (result) => result.warning, done });
  const remove = async (r) => {
    const text = `${r.doctor_name} will be told that this request was removed.`;
    if (await confirm({ title: "Remove this request?", text, action: "Remove", danger: true })) {
      run(() => api(`off-requests/${r.id}/`, { method: "DELETE" }), { success: "Request removed.", done });
    }
  };

  const waiting = requests.filter((r) => r.status === "pending");
  const decided = requests.filter((r) => r.status !== "pending");
  useEffect(() => onCount(waiting.length), [onCount, waiting.length]);

  const row = (r) => (
    <li key={r.id} className="py-3 flex flex-wrap items-center gap-x-6 gap-y-2">
      <div>
        <p><b className="font-semibold">{r.doctor_name}</b>, {r.date} {months[r.month - 1]} {r.year}</p>
        <p className="text-sm text-muted first-letter:uppercase">{r.type}{r.reason && `, ${r.reason}`}</p>
        {r.effects.length > 0 && <div className="mt-1"><IssueList issues={r.effects} /></div>}
      </div>
      <div className="ml-auto flex items-center gap-2">
        {r.status !== "pending" && <Status value={r.status} />}
        {r.status !== "approved" && <Button small variant={r.status === "pending" ? "primary" : "light"} onClick={() => review(r, "approved")}>Approve</Button>}
        {r.status !== "rejected" && <Button small variant="light" onClick={() => review(r, "rejected")}>Reject</Button>}
        {r.status !== "pending" && <Button small variant="quiet" onClick={() => remove(r)}>Remove</Button>}
      </div>
    </li>
  );

  return (
    <>
      <Section title="Time off to approve">
        {waiting.length ? <ul className="divide-y divide-line">{waiting.map(row)}</ul> : <Empty>Nothing is waiting for you.</Empty>}
      </Section>
      {decided.length > 0 && <Section title="Upcoming time off"><ul className="divide-y divide-line">{decided.map(row)}</ul></Section>}
    </>
  );
}
