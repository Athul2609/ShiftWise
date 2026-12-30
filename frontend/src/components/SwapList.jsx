import { dayName, months, shiftLabel } from "../utils/utils";
import { Button, Empty, Status } from "./ui";

export default function SwapList({ swaps, empty, actions, showStatus = true }) {
  if (!swaps.length) return <Empty>{empty}</Empty>;
  const describe = (plan, day, shift) => `${dayName(plan, day)} ${day} ${months[plan.month - 1]}, ${shiftLabel[shift].toLowerCase()} shift`;

  return (
    <ul className="divide-y divide-line">
      {swaps.map((swap) => (
        <li key={swap.id} className="py-3 flex flex-wrap items-center gap-x-6 gap-y-2">
          <div>
            <p><b className="font-semibold">{swap.requester_name}</b> gives {describe(swap.plan_details, swap.requester_date, swap.requester_shift)}</p>
            <p>
              <b className="font-semibold">{swap.target_name}</b>{" "}
              {swap.target_date ? `gives ${describe(swap.plan_details, swap.target_date, swap.target_shift)}` : "takes it, with nothing in return"}
            </p>
          </div>
          <div className="ml-auto flex items-center gap-2">
            {showStatus && <Status value={swap.status} label={swap.status_label} />}
            {actions(swap).map(([label, onClick], i) => <Button key={label} small variant={i ? "light" : "primary"} onClick={onClick}>{label}</Button>)}
          </div>
        </li>
      ))}
    </ul>
  );
}
