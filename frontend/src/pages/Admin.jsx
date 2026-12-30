import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { ROLES } from "../auth";
import { Button, Field, Input, Page, Section, Select, Status, Table, Td, Th } from "../components/ui";
import { useFeedback } from "../feedback";

const STREAKS = [
  ["no_of_consecutive_working_days", "Days worked in a row"],
  ["no_of_consecutive_night_shifts", "Nights in a row"],
  ["no_of_consecutive_offs", "Days off in a row"],
];

export default function Admin() {
  const { run, confirm } = useFeedback();
  const [doctors, setDoctors] = useState([]);
  const [edits, setEdits] = useState(null); // { doctorId: changed fields } while editing
  const [newDoctor, setNewDoctor] = useState({ name: "", email: "" });

  const load = useCallback(() => run(async () => setDoctors(await api("doctors/"))), [run]);
  useEffect(() => { load(); }, [load]);

  const edit = (id, field, value) => setEdits({ ...edits, [id]: { ...edits[id], [field]: value } });

  const save = () => run(async () => {
    for (const [id, body] of Object.entries(edits)) await api(`doctors/${id}/`, { method: "PATCH", body });
  }, { success: Object.keys(edits).length ? "The changes were saved." : undefined, done: () => { setEdits(null); load(); } });

  const add = (event) => {
    event.preventDefault();
    run(() => api("doctors/", { method: "POST", body: newDoctor }), { done: () => { setNewDoctor({ name: "", email: "" }); load(); } });
  };

  const remove = async (doctor) => {
    const text = "They will no longer be able to sign in. Past rosters keep their name.";
    if (await confirm({ title: `Remove ${doctor.name}?`, text, action: "Remove", danger: true })) {
      run(() => api(`doctors/${doctor.doctor_id}/`, { method: "DELETE" }), { success: `${doctor.name} was removed.`, done: load });
    }
  };

  return (
    <Page title="Doctors">
      <Section title="Add a doctor" hint="They sign in with a code sent to their email.">
        <form onSubmit={add} className="flex flex-wrap items-end gap-3">
          <Field label="Name" className="w-full sm:w-64"><Input required value={newDoctor.name} onChange={(e) => setNewDoctor({ ...newDoctor, name: e.target.value })} /></Field>
          <Field label="Email" className="w-full sm:w-64"><Input required type="email" value={newDoctor.email} onChange={(e) => setNewDoctor({ ...newDoctor, email: e.target.value })} /></Field>
          <Button type="submit">Add doctor</Button>
        </form>
      </Section>
      <Section
        title={`Everyone (${doctors.length})`}
        hint={edits && "The last four columns only matter until a doctor is on their first roster. After that they are worked out from past rosters."}
        actions={edits ? (
          <>
            <Button variant="light" onClick={() => setEdits(null)}>Cancel</Button>
            <Button onClick={save}>Save</Button>
          </>
        ) : <Button variant="light" onClick={() => setEdits({})}>Edit</Button>}
      >
        {!edits ? (
          <ul className="divide-y divide-line">
            {doctors.map((doctor) => (
              <li key={doctor.doctor_id} className="py-2 flex items-center gap-4">
                <div className="min-w-0 flex-1 sm:flex sm:items-center">
                  <p className="font-semibold sm:w-64">{doctor.name}</p>
                  <p className="text-sm text-muted break-words">{doctor.email}</p>
                </div>
                {doctor.role !== ROLES.DOCTOR && <Status value="approved" label={doctor.role === ROLES.ADMIN ? "Admin" : "Team manager"} />}
                <Button small variant="quiet" aria-label={`Remove ${doctor.name}`} onClick={() => remove(doctor)}>Remove</Button>
              </li>
            ))}
          </ul>
        ) : (
          <Table
            head={
              <tr>
                <Th>Name</Th><Th>Email</Th><Th>Role</Th>
                {STREAKS.map(([field, label]) => <Th key={field}>{label}</Th>)}<Th>Worked last night</Th>
              </tr>
            }
          >
            {doctors.map((doctor) => {
              const id = doctor.doctor_id;
              const value = (field) => edits[id]?.[field] ?? doctor[field];
              return (
                <tr key={id}>
                  <Td><Input aria-label="Name" className="w-full min-w-36" value={value("name")} onChange={(e) => edit(id, "name", e.target.value)} /></Td>
                  <Td><Input aria-label="Email" type="email" className="w-full min-w-52" value={value("email")} onChange={(e) => edit(id, "email", e.target.value)} /></Td>
                  <Td>
                    <Select aria-label="Role" value={value("role")} onChange={(e) => edit(id, "role", Number(e.target.value))}>
                      <option value={ROLES.DOCTOR}>Doctor</option>
                      <option value={ROLES.MANAGER}>Team manager</option>
                      <option value={ROLES.ADMIN}>Admin</option>
                    </Select>
                  </Td>
                  {STREAKS.map(([field, label]) => (
                    <Td key={field}><Input aria-label={label} type="number" min="0" className="w-20" value={value(field)} onChange={(e) => edit(id, field, e.target.value)} /></Td>
                  ))}
                  <Td><input aria-label="Worked last night" type="checkbox" className="w-5 h-5 accent-brand" checked={value("worked_last_shift")} onChange={(e) => edit(id, "worked_last_shift", e.target.checked)} /></Td>
                </tr>
              );
            })}
          </Table>
        )}
      </Section>
    </Page>
  );
}
