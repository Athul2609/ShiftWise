import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { ROLES } from "../auth";
import CreatePeriod from "../components/CreatePeriod";
import ManagePeriod from "../components/ManagePeriod";
import RequestReview from "../components/RequestReview";
import RulesForm from "../components/RulesForm";
import SwapReview from "../components/SwapReview";
import { Button, Empty, Page, Section } from "../components/ui";
import { useFeedback } from "../feedback";
import { planTitle } from "../utils/utils";

export default function ManageTeam() {
  const { run } = useFeedback();
  const [data, setData] = useState(null); // { plans, latest, previousTeams, previousDependents, doctors }
  const [refreshKey, setRefreshKey] = useState(0);
  const [tab, setTab] = useState("rosters");
  const [chosen, setChosen] = useState(null); // the period being looked at
  const [requestCount, setRequestCount] = useState(0);
  const [swapCount, setSwapCount] = useState(0);

  const load = useCallback(() => run(async () => {
    const [{ plans, latest }, doctors] = await Promise.all([api("plans/?drafts=true"), api("doctors/")]);
    // Start the next period from the latest teams, without anyone who has left
    const rosterable = doctors.filter((d) => d.role !== ROLES.ADMIN);
    const active = new Set(rosterable.map((d) => d.doctor_id));
    let previousTeams = null;
    let previousDependents = []; // anyone still dependent when the latest period ends stays so
    if (latest) {
      previousTeams = {};
      const details = await api(`plans/${latest.roster_id}/`);
      previousDependents = details.dependents.filter((d) => active.has(d.doctor) && d.dep_end === latest.end_date).map((d) => d.doctor);
      details.teams.filter((t) => active.has(t.doctor)).forEach((t) => {
        previousTeams[t.team_id] = [...(previousTeams[t.team_id] || []), t.doctor];
      });
    }
    setData({ plans, latest, previousTeams, previousDependents, doctors: rosterable });
  }), [run]);
  useEffect(() => { load(); }, [load]);

  const refresh = () => setRefreshKey((n) => n + 1);
  const created = (plan) => { setChosen(plan.roster_id); setTab("rosters"); load(); };

  const plans = data?.plans ?? [];
  const current = plans.some((p) => p.roster_id === chosen) ? chosen : plans[0]?.roster_id;
  const waiting = requestCount + swapCount;
  const tabs = [["rosters", "Rosters"], ["requests", "Requests"], ["new", "New period"], ["rules", "Rules"]];

  // Every tab stays mounted, so switching between them never loses unsaved edits
  const panel = (name) => ({ role: "tabpanel", id: `panel-${name}`, "aria-labelledby": `tab-${name}`, hidden: tab !== name, className: "space-y-6" });

  return (
    <Page title="Manage">
      <div role="tablist" aria-label="Manage" className="flex gap-1 border-b border-line overflow-x-auto">
        {tabs.map(([name, label]) => (
          <button
            key={name} type="button" role="tab" id={`tab-${name}`} aria-controls={`panel-${name}`} aria-selected={tab === name} onClick={() => setTab(name)}
            className={`px-4 py-3 -mb-px border-b-2 whitespace-nowrap ${tab === name ? "border-brand text-brand font-semibold" : "border-transparent text-muted hover:text-ink"}`}
          >
            {label}
            {name === "requests" && waiting > 0 && <span className="ml-2 px-2 py-0.5 rounded-full bg-red-700 text-white text-xs">{waiting}</span>}
          </button>
        ))}
      </div>

      <div {...panel("rosters")}>
        {data && plans.length === 0 && (
          <Section title="No current periods">
            <Empty>Create a period to start building its roster.</Empty>
            <Button className="mt-4" onClick={() => setTab("new")}>New period</Button>
          </Section>
        )}
        {plans.length > 1 && (
          <div className="flex flex-wrap gap-2" role="group" aria-label="Period">
            {plans.map((p) => (
              <Button key={p.roster_id} small variant={p.roster_id === current ? "primary" : "light"} aria-pressed={p.roster_id === current} onClick={() => setChosen(p.roster_id)}>
                {planTitle(p)}{p.status === "draft" && " (draft)"}
              </Button>
            ))}
          </div>
        )}
        {plans.map((plan) => (
          <div key={plan.roster_id} hidden={plan.roster_id !== current}>
            <ManagePeriod planId={plan.roster_id} doctors={data.doctors} refreshKey={refreshKey} onChanged={load} />
          </div>
        ))}
      </div>

      <div {...panel("requests")}>
        <RequestReview onChange={refresh} onCount={setRequestCount} />
        <SwapReview onChange={refresh} onCount={setSwapCount} />
      </div>

      <div {...panel("new")}>
        {data && (
          <CreatePeriod
            key={data.latest?.roster_id ?? "first"} latest={data.latest} plans={plans} previousTeams={data.previousTeams} previousDependents={data.previousDependents}
            doctors={data.doctors} onCreated={created}
          />
        )}
      </div>

      <div {...panel("rules")}><RulesForm /></div>
    </Page>
  );
}
