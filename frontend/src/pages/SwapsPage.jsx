import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import AskForSwap from "../components/AskForSwap";
import SwapList from "../components/SwapList";
import { Empty, Page, Section } from "../components/ui";
import { useFeedback } from "../feedback";

export default function SwapsPage() {
  const { user } = useAuth();
  const { run } = useFeedback();
  const [data, setData] = useState(null); // { plans, swaps }
  const doctorId = user?.doctorId;

  const load = useCallback(() => run(async () => {
    const [{ plans }, swaps] = await Promise.all([api("plans/"), api("swaps/")]);
    const details = await Promise.all(plans.map((plan) => api(`plans/${plan.roster_id}/`)));
    setData({ plans: details.filter((plan) => plan.teams.some((t) => t.doctor === doctorId)), swaps });
  }), [run, doctorId]);
  useEffect(() => { load(); }, [load]);

  const act = (swap, action) => run(() => api(`swaps/${swap.id}/${action}/`, { method: "POST" }), { done: load });

  return (
    <Page title="Shift swaps">
      <Section title="Ask for a swap" hint="Your colleague accepts first, then a manager approves it.">
        {data && (data.plans.length
          ? <AskForSwap {...data} doctorId={doctorId} onAsked={load} />
          : <Empty>You can swap shifts once you are on a published roster.</Empty>)}
      </Section>
      <Section title="Your swaps">
        <SwapList
          swaps={data?.swaps ?? []}
          empty="Swaps you ask for or are asked to take will show up here."
          actions={(swap) => {
            if (swap.status === "pending" && swap.target === doctorId) return [["Accept", () => act(swap, "accept")], ["Decline", () => act(swap, "decline")]];
            if (["pending", "accepted"].includes(swap.status) && swap.requester === doctorId) return [["Cancel", () => act(swap, "cancel")]];
            return [];
          }}
        />
      </Section>
    </Page>
  );
}
