import { useEffect, useState } from "react";
import { api } from "../api";
import { useFeedback } from "../feedback";
import { dayName, shiftLabel } from "../utils/utils";
import { Button, DependentTag, IssueList, Modal } from "./ui";

// Lists who could take a shift, best choice first, and what would go wrong with the others
export default function FindCover({ plan, roster, day, shift, team, onPick, onClose }) {
  const { run } = useFeedback();
  const [options, setOptions] = useState(null);

  useEffect(() => {
    run(async () => setOptions((await api(`plans/${plan.roster_id}/cover/`, {
      method: "POST", body: { roster, date: day, shift, team },
    })).options));
  }, [run, plan.roster_id, roster, day, shift, team]);

  return (
    <Modal onClose={onClose} title={`${shiftLabel[shift]} shift, ${dayName(plan, day)} ${day}`} actions={<Button variant="light" onClick={onClose}>Cancel</Button>}>
      <ul className="divide-y divide-line">
        {options?.map((option) => (
          <li key={option.doctor} className="py-3 flex justify-between items-start gap-4">
            <div>
              <b>{option.name}</b>{option.dependent && <DependentTag />}
              <p className="text-sm text-muted">{option.shifts} shifts this period, {option.nights} at night</p>
              {option.problems.length ? <IssueList issues={option.problems} /> : <p className="text-sm text-brand-dark">✓ Available</p>}
            </div>
            <Button small variant={option.problems.length ? "light" : "primary"} onClick={() => onPick(option.doctor)}>Add</Button>
          </li>
        ))}
        {options?.length === 0 && <li>Everyone on this team is already on the shift.</li>}
      </ul>
    </Modal>
  );
}
