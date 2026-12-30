import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useFeedback } from "../feedback";
import { months } from "../utils/utils";
import { Button, Empty, Section, Status } from "./ui";

export default function MyRequests() {
  const { run, confirm } = useFeedback();
  const [requests, setRequests] = useState([]);

  const load = useCallback(() => run(async () => setRequests(await api("off-requests/"))), [run]);
  useEffect(() => { load(); }, [load]);

  const cancel = async (request) => {
    const text = `Your ${request.type} request for ${request.date} ${months[request.month - 1]} will be removed.`;
    if (await confirm({ title: "Cancel this request?", text, action: "Cancel request", danger: true })) {
      run(() => api(`off-requests/${request.id}/`, { method: "DELETE" }), { success: "Request cancelled.", done: load });
    }
  };

  const today = new Date().setHours(0, 0, 0, 0);
  const upcoming = requests.filter((r) => new Date(r.year, r.month - 1, r.date) >= today);

  return (
    <Section title="Your upcoming time off">
      {upcoming.length === 0 ? <Empty>You have no upcoming time off.</Empty> : (
        <ul className="divide-y divide-line">
          {upcoming.map((r) => (
            <li key={r.id} className="py-3 flex flex-wrap items-center gap-x-4 gap-y-1">
              <span className="font-medium">{r.date} {months[r.month - 1]} {r.year}</span>
              <span className="text-muted first-letter:uppercase">{r.type}{r.reason && `, ${r.reason}`}</span>
              <span className="ml-auto flex items-center gap-2">
                <Status value={r.status} />
                <Button small variant="quiet" onClick={() => cancel(r)}>Cancel</Button>
              </span>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}
