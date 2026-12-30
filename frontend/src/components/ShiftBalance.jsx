import { Table, Td, Th } from "./ui";

const difference = (value) => (value === 0 ? "Average" : `${Math.abs(value)} ${value > 0 ? "more" : "fewer"}`);

export default function ShiftBalance({ balance }) {
  return (
    <details>
      <summary className="font-semibold cursor-pointer">Shift balance</summary>
      <p className="my-2 text-sm text-muted">
        The last two columns compare the three months before this period with the team average. New rosters even these out.
      </p>
      <Table
        head={<tr><Th>Team</Th><Th>Doctor</Th><Th>Shifts</Th><Th>Nights</Th><Th>Weekend days</Th><Th>Recent nights</Th><Th>Recent weekend days</Th></tr>}
      >
        {balance.map((row) => (
          <tr key={row.doctor}>
            <Td className="whitespace-nowrap">{row.team}</Td>
            <Td className="whitespace-nowrap">{row.name}</Td>
            <Td>{row.shifts}</Td>
            <Td>{row.nights}</Td>
            <Td>{row.weekends}</Td>
            <Td>{difference(row.recent_nights)}</Td>
            <Td>{difference(row.recent_weekends)}</Td>
          </tr>
        ))}
      </Table>
    </details>
  );
}
