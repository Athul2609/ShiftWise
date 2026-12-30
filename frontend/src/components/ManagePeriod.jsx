import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import { useFeedback } from "../feedback";
import { dependentLabel, formatTime, isDependentOn, planTitle, teamsBody } from "../utils/utils";
import FindCover from "./FindCover";
import RosterTable from "./RosterTable";
import ShiftBalance from "./ShiftBalance";
import TeamsEditor from "./TeamsEditor";
import { Button, IssueList, Modal, DependentTag, RemoveButton, Status } from "./ui";

const groupTeams = (teams) => teams.reduce((all, t) => ({ ...all, [t.team_id]: [...(all[t.team_id] || []), t.doctor] }), {});

const toBody = (roster) => Object.fromEntries(roster.map(({ date, day, night }) => [date, { day, night }]));

const History = ({ planId, onClose, onRestore }) => {
  const { run } = useFeedback();
  const [changes, setChanges] = useState(null);
  useEffect(() => { run(async () => setChanges(await api(`plans/${planId}/history/`))); }, [run, planId]);

  return (
    <Modal title="History" onClose={onClose} actions={<Button onClick={onClose}>Close</Button>}>
      <ul className="divide-y divide-line">
        {changes?.map((change, index) => (
          <li key={change.id} className="py-3">
            <div className="flex justify-between gap-2">
              <span><b>{change.action}</b> by {change.actor}<br /><small>{formatTime(change.created_at)}</small></span>
              {index > 0 && <Button small variant="light" onClick={() => onRestore(change)}>Restore</Button>}
            </div>
            {change.details.map((line) => <p key={line} className="text-sm">{line}</p>)}
          </li>
        ))}
        {changes?.length === 0 && <li>No changes yet.</li>}
      </ul>
    </Modal>
  );
};

export default function ManagePeriod({ planId, doctors, refreshKey, onChanged }) {
  const { run, confirm } = useFeedback();
  const [plan, setPlan] = useState(null);
  const [draft, setDraft] = useState(null); // the roster while editing
  const [issues, setIssues] = useState([]);
  const [teams, setTeams] = useState(null); // while editing
  const [dependents, setDependents] = useState([]); // while editing teams
  const [showHistory, setShowHistory] = useState(false);
  const [covering, setCovering] = useState(null); // { day, shift, team } being filled
  const [focus, setFocus] = useState(null); // { date, shift, team } to point out in the roster
  const lastCheck = useRef(0);

  const show = useCallback((data) => {
    setPlan(data);
    setIssues(data.issues);
    setDraft(null);
    setTeams(null);
    setFocus(null);
  }, []);
  const load = useCallback(() => run(async () => show(await api(`plans/${planId}/`))), [run, show, planId]);
  useEffect(() => { load(); }, [load]);

  // Something else on the page changed, such as an approved request. Bring in
  // the new details without touching edits in progress.
  const editing = useRef(false);
  editing.current = Boolean(draft || teams);
  useEffect(() => {
    if (!refreshKey) return;
    if (!editing.current) load();
    else api(`plans/${planId}/`).then(({ pending_requests }) => setPlan((p) => ({ ...p, pending_requests }))).catch(() => {});
  }, [refreshKey, load, planId]);

  const coverRoster = useMemo(() => draft && toBody(draft), [draft]);

  if (!plan) return null;

  const published = plan.status === "published";
  const generated = plan.roster.length > 0;
  const uncovered = issues.filter((i) => i.code === "uncovered").length;
  const errors = issues.filter((i) => i.severity === "error").length;

  const post = (action, body, success) =>
    run((force) => api(`plans/${planId}/${action}/`, { method: "POST", body: { ...body, version: plan.version, force } }), {
      success,
      done: (data) => {
        show(data);
        if (data.status !== plan.status) onChanged();
      },
    });

  const check = async (roster) => {
    setDraft(roster);
    lastCheck.current += 1;
    const thisCheck = lastCheck.current;
    try {
      const result = await api(`plans/${planId}/check/`, { method: "POST", body: { roster: toBody(roster) } });
      if (thisCheck === lastCheck.current) setIssues(result.issues); // ignore answers for older edits
    } catch {
      // The roster is checked again when it is saved
    }
  };
  const setShift = (day, shift, ids) => check(draft.map((row) => (row.date === day ? { ...row, [shift]: ids } : row)));

  const editCell = ({ day, shift, teamId, working }) => {
    const ids = draft.find((row) => row.date === day)[shift];
    return (
      <span className="inline-flex flex-wrap items-center gap-1">
        {working.map((m) => (
          <span key={m.doctor} className="inline-flex items-center gap-1 pl-2 pr-1 py-0.5 rounded-md border border-line bg-white whitespace-nowrap">
            {m.name}{isDependentOn(plan.dependents, m.doctor, day) && <DependentTag />}
            <RemoveButton label={`Remove ${m.name} from ${shift} ${day}`} onClick={() => setShift(day, shift, ids.filter((i) => i !== m.doctor))} />
          </span>
        ))}
        {working.length ? (
          <button
            type="button" title="Add a doctor" aria-label={`Find cover for ${shift} ${day}, ${teamId}`}
            className="w-9 h-9 sm:w-7 sm:h-7 rounded-md text-lg leading-none text-muted hover:bg-brand-soft hover:text-brand-dark focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand"
            onClick={() => setCovering({ day, shift, team: teamId })}
          >
            +
          </button>
        ) : (
          <Button small variant="light" aria-label={`Find cover for ${shift} ${day}, ${teamId}`} onClick={() => setCovering({ day, shift, team: teamId })}>Find cover</Button>
        )}
      </span>
    );
  };

  // Go to where a problem is, ready to fix it
  const goTo = ({ code, date, shift, team }) => {
    if (!draft) setDraft(plan.roster);
    setFocus({ date, shift, team });
    if (code === "uncovered" || code === "only_dependents") setCovering({ day: date, shift, team });
  };

  const regenerate = async () => {
    const question = { title: "Generate a new roster?", text: "It replaces this draft. You can get this one back from the history.", action: "Generate" };
    if (!generated || await confirm(question)) post("generate", {}, "The roster is ready to check.");
  };
  const publish = async () => {
    const question = { title: "Publish this roster?", text: `All ${plan.teams.length} doctors on it will see it and be notified by email.`, action: "Publish roster" };
    if (await confirm(question)) post("publish", {}, "The roster is published and the team has been notified.");
  };
  const remove = async () => {
    const question = { title: "Delete this draft?", text: "The period, its teams and its roster will be deleted. This can't be undone.", action: "Delete draft", danger: true };
    if (await confirm(question)) run(() => api(`plans/${planId}/`, { method: "DELETE" }), { success: "The draft was deleted.", done: onChanged });
  };

  const teamGroups = Object.entries(groupTeams(plan.teams));

  return (
    <section className="bg-white border border-line rounded-xl p-4 sm:p-6 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold flex flex-wrap items-center gap-3">{planTitle(plan)} <Status value={plan.status} /></h2>
        <div className="flex flex-wrap gap-2">
          {draft ? (
            <>
              <Button variant="light" onClick={load}>Cancel</Button>
              <Button onClick={() => post("roster", { roster: toBody(draft) }, "The roster was saved.")}>Save roster</Button>
            </>
          ) : !teams && (
            <>
              {!published && <Button variant="quiet" onClick={remove}>Delete</Button>}
              {generated && <Button variant="quiet" onClick={() => setShowHistory(true)}>History</Button>}
              {!published && generated && <Button variant="light" onClick={regenerate}>Generate again</Button>}
              {generated && <Button variant="light" onClick={() => setDraft(plan.roster)}>Edit roster</Button>}
              {!published && generated && <Button onClick={publish}>Publish</Button>}
            </>
          )}
        </div>
      </div>

      {plan.pending_requests > 0 && (
        <p className="px-4 py-3 rounded-lg bg-warn-soft border border-warn-line text-warn-ink">
          {plan.pending_requests} time off request{plan.pending_requests > 1 ? "s" : ""} in this period still need{plan.pending_requests > 1 ? "" : "s"} a decision. Only approved requests are kept free.
        </p>
      )}

      {!generated && (
        <div className="text-center py-10 px-4 rounded-lg bg-page">
          <h3 className="text-lg font-semibold">Ready to generate</h3>
          <p className="text-muted mt-1 mb-4">Check the teams below first. It can take a few seconds.</p>
          <Button disabled={!!teams} onClick={regenerate}>Generate roster</Button>
        </div>
      )}

      {generated && (
        <>
          {issues.length === 0 ? (
            <p className="px-4 py-3 rounded-lg bg-brand-soft border border-brand-light text-brand-dark">✓ Every shift is covered and no rules are broken.</p>
          ) : (
            <details open={errors > 0} className={`px-4 py-3 rounded-lg border ${errors ? "bg-bad-soft border-bad-line text-bad-ink" : "bg-warn-soft border-warn-line text-warn-ink"}`}>
              <summary className="font-medium cursor-pointer">
                {uncovered > 0 && `${uncovered} uncovered shift${uncovered > 1 ? "s" : ""}. `}
                {errors - uncovered > 0 && `${errors - uncovered} broken rule${errors - uncovered > 1 ? "s" : ""}. `}
                {issues.length - errors > 0 && `${issues.length - errors} warning${issues.length - errors > 1 ? "s" : ""}.`}
              </summary>
              <div className="mt-2 max-h-48 overflow-y-auto"><IssueList issues={issues} onPick={teams ? undefined : goTo} /></div>
            </details>
          )}
          <RosterTable plan={plan} roster={draft || plan.roster} renderCell={draft && editCell} focus={focus} />
          {!draft && <ShiftBalance balance={plan.balance} />}
        </>
      )}

      <div className="pt-6 border-t border-line">
        <div className="flex items-center justify-between mb-3">
          <h3 className="font-semibold">Teams</h3>
          {teams ? (
            <div className="flex gap-2">
              <Button small variant="light" onClick={load}>Cancel</Button>
              <Button small onClick={() => post("teams", teamsBody(teams, dependents), "The teams were saved.")}>Save teams</Button>
            </div>
          ) : (
            <Button small variant="light" disabled={!!draft} onClick={() => { setTeams(groupTeams(plan.teams)); setDependents(plan.dependents); }}>Edit teams</Button>
          )}
        </div>
        {teams ? (
          <>
            {generated && <p className="mb-3 text-sm text-muted">Anyone you remove also comes off this roster. Marking someone as dependent doesn&apos;t move their shifts, so check the warnings after saving.</p>}
            <TeamsEditor teams={teams} dependents={dependents} period={plan} doctors={doctors} onTeams={setTeams} onDependents={setDependents} />
          </>
        ) : teamGroups.map(([team, ids]) => (
          <p key={team} className="py-1">
            <span className="font-medium">{team}</span>{" "}
            <span className="text-muted">
              {ids.map((id) => {
                const label = dependentLabel(plan.dependents, id, plan);
                return plan.teams.find((t) => t.doctor === id).name + (label && ` (${label})`);
              }).join(", ")}
            </span>
          </p>
        ))}
      </div>

      {covering && (
        <FindCover
          plan={plan} roster={coverRoster} {...covering}
          onClose={() => setCovering(null)}
          onPick={(doctor) => {
            const { day, shift } = covering;
            setShift(day, shift, [...draft.find((row) => row.date === day)[shift], doctor]);
            setCovering(null);
          }}
        />
      )}
      {showHistory && (
        <History
          planId={planId}
          onClose={() => setShowHistory(false)}
          onRestore={(change) => { setShowHistory(false); post(`history/${change.id}/restore`, {}, "That version was restored."); }}
        />
      )}
    </section>
  );
}
