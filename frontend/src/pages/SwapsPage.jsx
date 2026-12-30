import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import SwapList from "../components/SwapList";
import { Button, Empty, Field, Page, Section, Select } from "../components/ui";
import { useFeedback } from "../feedback";
import { planTitle, upcomingShifts } from "../utils/utils";

export default function SwapsPage() {
  const { user } = useAuth();
  const { run } = useFeedback();
  const [plans, setPlans] = useState([]);
  const [swaps, setSwaps] = useState([]);
  const [planId, setPlanId] = useState("");
  const [mine, setMine] = useState("");
  const [colleague, setColleague] = useState("");
  const [theirs, setTheirs] = useState("");

  const load = useCallback(() => run(async () => {
    const [{ plans: list }, swapList] = await Promise.all([api("plans/"), api("swaps/")]);
    const details = await Promise.all(list.map((plan) => api(`plans/${plan.roster_id}/`)));
    const usable = details.filter((plan) => plan.teams.some((t) => t.doctor === user?.doctorId));
    setPlans(usable);
    setSwaps(swapList);
    setPlanId((current) => current || usable[0]?.roster_id || "");
  }), [run, user?.doctorId]);
  useEffect(() => { load(); }, [load]);

  const plan = plans.find((p) => p.roster_id === planId);
  const teammates = useMemo(() => {
    const team = plan?.teams.find((t) => t.doctor === user?.doctorId)?.team_id;
    return plan ? plan.teams.filter((t) => t.team_id === team && t.doctor !== user.doctorId) : [];
  }, [plan, user]);
  const myShifts = plan ? upcomingShifts(plan, user?.doctorId) : [];
  const theirShifts = plan && colleague ? upcomingShifts(plan, Number(colleague)) : [];

  const submit = () => {
    const give = myShifts.find((s) => s.key === mine);
    const take = theirShifts.find((s) => s.key === theirs);
    run(() => api("swaps/", {
      method: "POST",
      body: {
        plan: planId, requester_date: give.day, requester_shift: give.shift,
        target: Number(colleague), target_date: take?.day ?? null, target_shift: take?.shift ?? null,
      },
    }), {
      success: "Your colleague has been asked. A manager approves the swap once they accept.",
      done: () => { setMine(""); setColleague(""); setTheirs(""); load(); },
    });
  };

  const act = (swap, action) => run(() => api(`swaps/${swap.id}/${action}/`, { method: "POST" }), { done: load });

  const choosePlan = (id) => { setPlanId(id); setMine(""); setColleague(""); setTheirs(""); };

  return (
    <Page title="Shift swaps">
      <Section title="Ask for a swap" hint="Your colleague accepts first, then a manager approves it.">
        {!plan ? <Empty>You can swap shifts once you are on a published roster.</Empty> : (
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 items-end">
            {plans.length > 1 && (
              <Field label="Period" className="sm:col-span-2 lg:col-span-4 max-w-xs">
                <Select value={planId} onChange={(e) => choosePlan(Number(e.target.value))}>
                  {plans.map((p) => <option key={p.roster_id} value={p.roster_id}>{planTitle(p)}</option>)}
                </Select>
              </Field>
            )}
            <Field label="Shift to give">
              <Select value={mine} onChange={(e) => setMine(e.target.value)}>
                <option value="">Choose a shift</option>
                {myShifts.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
              </Select>
            </Field>
            <Field label="Colleague">
              <Select value={colleague} onChange={(e) => { setColleague(e.target.value); setTheirs(""); }}>
                <option value="">Choose a colleague</option>
                {teammates.map((t) => <option key={t.doctor} value={t.doctor}>{t.name}</option>)}
              </Select>
            </Field>
            <Field label="Shift to take in return">
              <Select value={theirs} disabled={!colleague} onChange={(e) => setTheirs(e.target.value)}>
                <option value="">None, just cover mine</option>
                {theirShifts.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
              </Select>
            </Field>
            <Button disabled={!mine || !colleague} onClick={submit}>Ask</Button>
          </div>
        )}
      </Section>
      <Section title="Your swaps">
        <SwapList
          swaps={swaps}
          empty="Swaps you ask for or are asked to take will show up here."
          actions={(swap) => {
            if (swap.status === "pending" && swap.target === user?.doctorId) return [["Accept", () => act(swap, "accept")], ["Decline", () => act(swap, "decline")]];
            if (["pending", "accepted"].includes(swap.status) && swap.requester === user?.doctorId) return [["Cancel", () => act(swap, "cancel")]];
            return [];
          }}
        />
      </Section>
    </Page>
  );
}
