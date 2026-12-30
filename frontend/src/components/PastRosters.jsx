import { useEffect, useState } from "react";
import { api } from "../api";
import { useFeedback } from "../feedback";
import { downloadExcel } from "../utils/excel";
import { planTitle } from "../utils/utils";
import RosterTable from "./RosterTable";
import { Button, Section, Select } from "./ui";

export default function PastRosters({ highlight }) {
  const { run } = useFeedback();
  const [plans, setPlans] = useState([]);
  const [plan, setPlan] = useState(null);

  useEffect(() => { run(async () => setPlans((await api("plans/?past=true")).plans)); }, [run]);
  if (!plans.length) return null;

  const choose = (id) => (id ? run(async () => setPlan(await api(`plans/${id}/`))) : setPlan(null));

  return (
    <Section
      title="Past rosters"
      actions={
        <>
          <Select aria-label="Past roster" value={plan?.roster_id ?? ""} onChange={(e) => choose(e.target.value)}>
            <option value="">Choose a period</option>
            {plans.map((p) => <option key={p.roster_id} value={p.roster_id}>{planTitle(p)}</option>)}
          </Select>
          {plan && <Button small variant="light" onClick={() => run(() => downloadExcel(plan))}>Download</Button>}
        </>
      }
    >
      {!plan && <p className="text-muted">Choose a period to see its roster.</p>}
      {plan && <RosterTable plan={plan} roster={plan.roster} highlight={highlight} />}
    </Section>
  );
}
