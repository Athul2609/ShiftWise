import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useFeedback } from "../feedback";
import SwapList from "./SwapList";
import { Section } from "./ui";

export default function SwapReview({ onChange, onCount }) {
  const { run } = useFeedback();
  const [swaps, setSwaps] = useState([]);
  const load = useCallback(() => run(async () => setSwaps(await api("swaps/?review=true"))), [run]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => onCount(swaps.length), [onCount, swaps.length]);

  const act = (swap, action) =>
    run((force) => api(`swaps/${swap.id}/${action}/`, { method: "POST", body: { force } }), { done: () => { load(); onChange?.(); } });

  return (
    <Section title="Swaps to approve">
      <SwapList showStatus={false} swaps={swaps} empty="No swaps are waiting." actions={(s) => [["Approve", () => act(s, "approve")], ["Reject", () => act(s, "reject")]]} />
    </Section>
  );
}
