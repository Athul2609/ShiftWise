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
import { daysAway, planTitle, SHIFTS, upcomingShifts } from "../utils/utils";

export default function HomePage() {
  const { user } = useAuth();
  const { run } = useFeedback();
  const [plans, setPlans] = useState(null);
  const [onlyMine, setOnlyMine] = useState(false);
  const [showEarlier, setShowEarlier] = useState(false);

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
      {plans?.map((plan) => {
        const earlier = plan.roster.filter((row) => daysAway(plan, row.date) < 0).length;
        const rows = plan.roster.filter((row) => (showEarlier || daysAway(plan, row.date) >= 0) && (!onlyMine || isMine(row)));
        return (
          <Section
            key={plan.roster_id}
            title={planTitle(plan)}
            actions={
              <>
                {rostered && (
                  <Button small variant="light" aria-pressed={onlyMine} onClick={() => setOnlyMine(!onlyMine)}>{onlyMine ? "Show everyone" : "Show my shifts"}</Button>
                )}
                <Button small variant="light" onClick={() => run(() => downloadExcel(plan))}>Download</Button>
              </>
            }
          >
            {earlier > 0 && (
              <Button small variant="quiet" className="mb-2 -ml-3" onClick={() => setShowEarlier(!showEarlier)}>
                {showEarlier ? "Hide earlier days" : `Show ${earlier} earlier day${earlier > 1 ? "s" : ""}`}
              </Button>
            )}
            {rows.length ? <RosterTable plan={plan} roster={rows} highlight={doctorId} /> : <Empty>You have no more shifts in this period.</Empty>}
          </Section>
        );
      })}
      {rostered && <MyRequests />}
      <PastRosters highlight={doctorId} />
    </Page>
  );
}
