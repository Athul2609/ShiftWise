import { useState } from "react";
import { api } from "../api";
import { useFeedback } from "../feedback";
import { swapShiftLabel, upcomingShifts } from "../utils/utils";
import { ShiftMark } from "./icons";
import { Button, Empty } from "./ui";

const Step = ({ title, columns, children }) => (
  <div>
    <h3 className="font-semibold mb-2">{title}</h3>
    <div className={columns ? "grid grid-cols-2 sm:flex sm:flex-wrap gap-2" : "flex flex-wrap gap-2"} role="group" aria-label={title}>{children}</div>
  </div>
);

const Choice = ({ chosen, shift, children, ...props }) => (
  <Button small variant={chosen ? "primary" : "light"} aria-pressed={chosen} className="inline-flex items-center gap-2 text-left" {...props}>
    {shift && <ShiftMark shift={shift} />}<span>{children}</span>
  </Button>
);

// Pick one of your shifts, then a colleague who can take it, then what you take in return.
// The server only offers swaps that don't break a rule.
export default function AskForSwap({ plans, swaps, doctorId, onAsked }) {
  const { run } = useFeedback();
  const [mine, setMine] = useState(null);
  const [options, setOptions] = useState(null); // colleagues who can take that shift
  const [colleague, setColleague] = useState(null);
  const [inReturn, setInReturn] = useState(null); // { date, shift }, or "none" to only have it covered

  const isAsked = (s) => swaps.some((swap) => (
    ["pending", "accepted"].includes(swap.status) && swap.requester === doctorId && swap.plan === s.plan.roster_id && swap.requester_date === s.day
  ));
  const shifts = plans.flatMap((plan) => upcomingShifts(plan, doctorId));

  const chooseShift = (s) => {
    setMine(s);
    setOptions(null);
    setColleague(null);
    setInReturn(null);
    run(() => api(`swaps/options/?plan=${s.plan.roster_id}&date=${s.day}&shift=${s.shift}`), { done: (data) => setOptions(data.options) });
  };
  const chooseColleague = (option) => {
    setColleague(option);
    setInReturn(null);
  };

  const ask = () => run(() => api("swaps/", {
    method: "POST",
    body: {
      plan: mine.plan.roster_id, requester_date: mine.day, requester_shift: mine.shift, target: colleague.doctor,
      target_date: inReturn === "none" ? null : inReturn.date, target_shift: inReturn === "none" ? null : inReturn.shift,
    },
  }), {
    success: `${colleague.name} has been asked. A manager approves the swap once they accept.`,
    done: () => { setMine(null); setOptions(null); setColleague(null); setInReturn(null); onAsked(); },
  });

  if (!shifts.length) return <Empty>You have no upcoming shifts to swap.</Empty>;
  return (
    <div className="space-y-6">
      <Step columns title="Which shift do you want to give away?">
        {shifts.map((s) => (
          <Choice key={s.key} shift={s.shift} chosen={mine?.key === s.key} disabled={isAsked(s)} onClick={() => chooseShift(s)}>
            {s.label}{isAsked(s) && " (already asked)"}
          </Choice>
        ))}
      </Step>
      {options?.length === 0 && <Empty>Nobody on your team can take this shift without breaking a rule. Speak to your manager.</Empty>}
      {options?.length > 0 && (
        <Step title="Who should take it?">
          {options.map((o) => <Choice key={o.doctor} chosen={colleague?.doctor === o.doctor} onClick={() => chooseColleague(o)}>{o.name}</Choice>)}
        </Step>
      )}
      {colleague && (
        <Step columns title="Which shift will you take in return?">
          {colleague.can_cover && <Choice chosen={inReturn === "none"} onClick={() => setInReturn("none")}>None, just cover mine</Choice>}
          {colleague.returns.map((r) => (
            <Choice key={`${r.date}-${r.shift}`} shift={r.shift} chosen={inReturn === r} onClick={() => setInReturn(r)}>{swapShiftLabel(mine.plan, r.date, r.shift)}</Choice>
          ))}
        </Step>
      )}
      {inReturn && <Button onClick={ask}>Ask {colleague.name}</Button>}
    </div>
  );
}
