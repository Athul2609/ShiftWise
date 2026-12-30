import { useState } from "react";
import { dependentLabel } from "../utils/utils";
import DependentChoice from "./DependentChoice";
import { Button, DependentTag, RemoveButton } from "./ui";

// `teams` is { teamName: [doctorId] }, `dependents` is [{ doctor, dep_start, dep_end }]
export default function TeamsEditor({ teams, dependents, period, doctors, onTeams, onDependents }) {
  const [choosing, setChoosing] = useState(null); // the doctor whose dependence is being set
  const [names] = useState(() => Object.fromEntries(doctors.map((d) => [d.doctor_id, d.name])));
  const assigned = new Set(Object.values(teams).flat());
  const available = doctors.filter((d) => !assigned.has(d.doctor_id));

  const addTeam = () => {
    let number = Object.keys(teams).length + 1;
    while (teams[`Team ${number}`]) number += 1;
    onTeams({ ...teams, [`Team ${number}`]: [] });
  };
  const removeTeam = (team) => {
    const rest = { ...teams };
    delete rest[team];
    onTeams(rest);
  };

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted">Click a name if they are dependent, meaning they should only work alongside someone else from their team.</p>
      {Object.entries(teams).map(([team, members]) => (
        <div key={team} role="group" aria-label={team} className="p-4 bg-page border border-line rounded-lg">
          <div className="flex justify-between mb-2">
            <h4 className="font-medium">{team} <span className="text-sm font-normal text-muted">({members.length})</span></h4>
            <RemoveButton label={`Remove ${team}`} onClick={() => removeTeam(team)} />
          </div>
          <div className="flex flex-wrap gap-2">
            {members.map((id) => (
              <span key={id} className="inline-flex items-center gap-1 pl-3 pr-2 py-1 rounded-full bg-white border border-line">
                <button type="button" title="Change whether they are dependent" className="hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand rounded" onClick={() => setChoosing(id)}>
                  {names[id]}{dependentLabel(dependents, id, period) && <DependentTag>{dependentLabel(dependents, id, period)}</DependentTag>}
                </button>
                <RemoveButton label={`Remove ${names[id]}`} onClick={() => onTeams({ ...teams, [team]: members.filter((m) => m !== id) })} />
              </span>
            ))}
            {members.length === 0 && <span className="text-sm text-muted">Nobody yet</span>}
          </div>
        </div>
      ))}
      <Button small variant="light" onClick={addTeam}>Add team</Button>
      {available.length > 0 && (
        <div className="pt-2">
          <h4 className="font-medium">Not on a team</h4>
          <ul className="mt-1 divide-y divide-line max-w-xl">
            {available.map((d) => (
              <li key={d.doctor_id} className="py-2 flex flex-wrap items-center justify-between gap-2">
                {d.name}
                <span className="flex flex-wrap gap-2">
                  {Object.entries(teams).map(([team, members]) => (
                    <Button key={team} small variant="light" aria-label={`Add ${d.name} to ${team}`} onClick={() => onTeams({ ...teams, [team]: [...members, d.doctor_id] })}>
                      + {team}
                    </Button>
                  ))}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {choosing && (
        <DependentChoice
          name={names[choosing]} row={dependents.find((d) => d.doctor === choosing)} period={period}
          onClose={() => setChoosing(null)}
          onSave={(days) => {
            const others = dependents.filter((d) => d.doctor !== choosing);
            onDependents(days ? [...others, { doctor: choosing, ...days }] : others);
            setChoosing(null);
          }}
        />
      )}
    </div>
  );
}
