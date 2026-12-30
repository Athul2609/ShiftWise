import { useEffect, useState } from "react";
import { api } from "../api";
import { useFeedback } from "../feedback";
import { Button, Field, Input, Section } from "./ui";

const LABELS = {
  min_shifts_per_month: "Minimum shifts a month",
  max_shifts_per_month: "Maximum shifts a month",
  max_day_shifts_per_month: "Maximum day shifts a month",
  max_night_shifts_per_month: "Maximum night shifts a month",
  max_consecutive_days: "Working days in a row",
  max_consecutive_nights: "Nights in a row",
  max_consecutive_offs: "Days off in a row",
  max_saturdays_per_month: "Saturdays a month",
  max_sundays_per_month: "Sundays a month",
};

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
      <form onSubmit={submit} className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {Object.entries(LABELS).map(([name, label]) => (
          <Field key={name} label={label}>
            <Input type="number" min="0" max="31" required value={rules[name]} onChange={(e) => setRules({ ...rules, [name]: e.target.value })} />
          </Field>
        ))}
        <div className="self-end"><Button type="submit">Save rules</Button></div>
      </form>
    </Section>
  );
}
