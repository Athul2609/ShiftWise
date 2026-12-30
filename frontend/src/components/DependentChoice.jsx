import { useState } from "react";
import { isWholePeriod } from "../utils/utils";
import RangeCalendar from "./RangeCalendar";
import { Button, Modal } from "./ui";

const CHOICES = [
  ["none", "Works independently"],
  ["whole", "Dependent for the whole period", "Also carries over to the next period."],
  ["some", "Dependent for some days"],
];

// `row` is the doctor's { dep_start, dep_end }, if any. `onSave` gets the new days, or null for none.
export default function DependentChoice({ name, row, period, onSave, onClose }) {
  const whole = { dep_start: period.start_date, dep_end: period.end_date };
  const [choice, setChoice] = useState(!row ? "none" : isWholePeriod(row, period) ? "whole" : "some");
  const [days, setDays] = useState(() => (choice === "some" ? { dep_start: row.dep_start, dep_end: row.dep_end } : null));
  const result = { none: null, whole, some: days }[choice];

  return (
    <Modal
      title={name} onClose={onClose}
      actions={
        <>
          <Button variant="light" onClick={onClose}>Cancel</Button>
          <Button disabled={choice === "some" && !days} onClick={() => onSave(result)}>Done</Button>
        </>
      }
    >
      <fieldset className="space-y-2 pb-1">
        <legend className="text-sm text-muted mb-2">A dependent doctor should only work alongside someone else from their team.</legend>
        {CHOICES.map(([value, label, hint]) => (
          <label key={value} className={`flex gap-3 p-3 rounded-lg border cursor-pointer ${choice === value ? "border-brand bg-brand-soft" : "border-line"}`}>
            <input type="radio" name="dependent" aria-label={label} checked={choice === value} onChange={() => setChoice(value)} className="accent-brand" />
            <span><span className="font-medium">{label}</span>{hint && <span className="block text-sm text-muted">{hint}</span>}</span>
          </label>
        ))}
      </fieldset>
      {choice === "some" && (
        <div className="mt-4 pb-1">
          <RangeCalendar
            fixedMonth start={period} selected={days && { month: period.month, year: period.year, from: days.dep_start, to: days.dep_end }}
            isDisabled={(date) => date.getDate() < period.start_date || date.getDate() > period.end_date}
            onChange={({ from, to }) => setDays({ dep_start: from, dep_end: to })}
          />
        </div>
      )}
    </Modal>
  );
}
