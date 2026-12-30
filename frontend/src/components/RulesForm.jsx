import { useEffect, useState } from "react";
import { api } from "../api";
import { useFeedback } from "../feedback";
import { Button, Field, Input, Section } from "./ui";

const GROUPS = [
  ["In a month", {
    min_shifts_per_month: "Fewest shifts",
    max_shifts_per_month: "Most shifts",
    max_day_shifts_per_month: "Most day shifts",
    max_night_shifts_per_month: "Most night shifts",
    max_saturdays_per_month: "Most Saturdays",
    max_sundays_per_month: "Most Sundays",
  }],
  ["In a row", {
    max_consecutive_days: "Most working days",
    max_consecutive_nights: "Most nights",
    max_consecutive_offs: "Most days off",
  }],
];

export default function RulesForm() {
  const { run } = useFeedback();
  const [rules, setRules] = useState(null);
  useEffect(() => { run(async () => setRules(await api("rules/"))); }, [run]);
  if (!rules) return null;

  const submit = (event) => {
    event.preventDefault();
    run(() => api("rules/", { method: "PATCH", body: rules }), { success: "The rules were saved. They apply to rosters you generate or edit from now on.", done: setRules });
  };

  return (
    <Section title="Scheduling rules" hint="Used when rosters are generated and checked.">
      <form onSubmit={submit} className="space-y-6">
        {GROUPS.map(([group, labels]) => (
          <fieldset key={group}>
            <legend className="font-semibold mb-2">{group}</legend>
            <div className="grid grid-cols-2 lg:grid-cols-3 gap-4">
              {Object.entries(labels).map(([name, label]) => (
                <Field key={name} label={label}>
                  <Input type="number" min="0" max="31" required value={rules[name]} onChange={(e) => setRules({ ...rules, [name]: e.target.value })} />
                </Field>
              ))}
            </div>
          </fieldset>
        ))}
        <Button type="submit">Save rules</Button>
      </form>
    </Section>
  );
}
