import { useEffect, useState } from "react";
import { api } from "../api";
import { months } from "../utils/utils";

export default function OffDoctorsByDate({ day, month, year }) {
  const [names, setNames] = useState(null);

  useEffect(() => {
    setNames(null);
    if (!day) return undefined;
    let current = true; // ignore answers for a day the pointer has left
    const timer = setTimeout(() => {
      api(`off-requests/on/${year}/${month}/${day}/`).then((data) => current && setNames(data)).catch(() => {});
    }, 150);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [day, month, year]);

  let text = "Point at or select a date to see who else has asked for it.";
  if (day) {
    const date = `${day} ${months[month - 1]}`;
    if (!names) text = `Checking ${date}...`;
    else text = names.length ? `Asked for ${date}: ${names.join(", ")}` : `Nobody has asked for ${date}.`;
  }
  return <p className="text-sm text-muted" aria-live="polite">{text}</p>;
}
