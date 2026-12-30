import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { ROLES, useAuth } from "../auth";
import MyRequests from "../components/MyRequests";
import NextShifts from "../components/NextShifts";
import PastRosters from "../components/PastRosters";
import RosterTable from "../components/RosterTable";
import { Button, Empty, Page, Section } from "../components/ui";
import { useFeedback } from "../feedback";
import { downloadExcel } from "../utils/excel";
import { planTitle, SHIFTS, upcomingShifts } from "../utils/utils";

export default function HomePage() {
  const { user } = useAuth();
  const { run } = useFeedback();
  const [plans, setPlans] = useState(null);
  const [onlyMine, setOnlyMine] = useState(false);

  const load = useCallback(() => run(async () => {
    const { plans: list } = await api("plans/");
    setPlans(await Promise.all(list.map((plan) => api(`plans/${plan.roster_id}/`))));
  }), [run]);
  useEffect(() => { load(); }, [load]);

  const doctorId = user?.doctorId;
  const rostered = user?.role !== ROLES.ADMIN;
  const isMine = (row) => SHIFTS.some((shift) => row[shift].includes(doctorId));

  return (
    <Page title="Roster">
      {plans?.length === 0 && <Section title="No roster yet"><Empty>The next roster will show up here once it is published.</Empty></Section>}
      {plans?.length > 0 && rostered && <NextShifts shifts={plans.flatMap((plan) => upcomingShifts(plan, doctorId))} doctorId={doctorId} />}
      {plans?.map((plan) => (
        <Section
          key={plan.roster_id}
          title={planTitle(plan)}
          actions={
            <>
              {rostered && (
                <Button small variant="light" aria-pressed={onlyMine} onClick={() => setOnlyMine(!onlyMine)}>{onlyMine ? "Show all days" : "Show my shifts"}</Button>
              )}
              <Button small variant="light" onClick={() => run(() => downloadExcel(plan))}>Download</Button>
            </>
          }
        >
          <RosterTable plan={plan} roster={onlyMine ? plan.roster.filter(isMine) : plan.roster} highlight={doctorId} />
        </Section>
      ))}
      {rostered && <MyRequests />}
      <PastRosters highlight={doctorId} />
    </Page>
  );
}
