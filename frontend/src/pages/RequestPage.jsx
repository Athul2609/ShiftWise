import { useState } from "react";
import { api } from "../api";
import Calendar from "../components/Calendar";
import MyRequests from "../components/MyRequests";
import OffDoctorsByDate from "../components/OffDoctorsByDate";
import { Button, Field, Input, Page, Section } from "../components/ui";
import { useFeedback } from "../feedback";
import { months } from "../utils/utils";

const TYPES = [
  ["off", "Day off", "Keeps the day free. Doesn't change how many shifts you work."],
  ["leave", "Leave", "Counts as leave, and lowers your minimum shifts."],
];

export default function RequestPage() {
  const { run } = useFeedback();
  const today = new Date();
  const [shown, setShown] = useState({ month: today.getMonth() + 1, year: today.getFullYear() });
  const [dates, setDates] = useState([]);
  const [preview, setPreview] = useState(null);
  const [type, setType] = useState("off");
  const [reason, setReason] = useState("");
  const [sent, setSent] = useState(0);
  const { month, year } = shown;

  const move = (next) => {
    setShown(next);
    setDates([]);
    setPreview(null);
  };
  const toggle = (day) => {
    setPreview(day);
    setDates(dates.includes(day) ? dates.filter((d) => d !== day) : [...dates, day].sort((a, b) => a - b));
  };
  const submit = (event) => {
    event.preventDefault();
    run(() => api("off-requests/", { method: "POST", body: { dates, month, year, type, reason } }), {
      success: "Your request was sent to your manager for approval.",
      done: () => { setDates([]); setReason(""); setSent((n) => n + 1); },
    });
  };

  return (
    <Page title="Time off">
      <Section title="Request time off">
        <form onSubmit={submit} className="grid md:grid-cols-2 gap-8">
          <div className="space-y-3 w-fit">
            <Calendar month={month} year={year} selected={dates} onToggle={toggle} onMove={move} onPreview={setPreview} />
            <OffDoctorsByDate day={preview} month={month} year={year} />
          </div>
          <div className="space-y-4">
            <fieldset className="space-y-2">
              <legend className="text-sm text-muted mb-1">Type</legend>
              {TYPES.map(([value, label, hint]) => (
                <label key={value} className={`flex gap-3 p-3 rounded-lg border cursor-pointer ${type === value ? "border-brand bg-brand-soft" : "border-line"}`}>
                  <input type="radio" name="type" aria-label={label} checked={type === value} onChange={() => setType(value)} className="accent-brand" />
                  <span><span className="font-medium">{label}</span><span className="block text-sm text-muted">{hint}</span></span>
                </label>
              ))}
            </fieldset>
            <Field label="Reason (optional, only managers see it)">
              <Input maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />
            </Field>
            <p className="text-muted">
              {dates.length ? <>Asking for <b className="text-ink">{dates.join(", ")} {months[month - 1]}</b></> : "Choose one or more dates."}
            </p>
            <Button type="submit" disabled={!dates.length}>Send request</Button>
          </div>
        </form>
      </Section>
      <MyRequests key={sent} />
    </Page>
  );
}
