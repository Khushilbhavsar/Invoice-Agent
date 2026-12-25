import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { axisSteps, inr, monthName, shortInr } from "../lib/format";

/** GST per month. One measure, so one colour and no legend. */
export function GstChart({ months }: { months: { month: string; gst: number }[] }) {
  const data = months.map(({ month, gst }) => ({ name: monthName(month), gst }));
  const steps = axisSteps(Math.max(...months.map((month) => month.gst)));
  return (
    <>
      <div className="h-64" aria-hidden>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 0, bottom: 0, left: 0 }} accessibilityLayer={false}>
            <CartesianGrid vertical={false} stroke="var(--color-line)" />
            <XAxis
              dataKey="name"
              tickLine={false}
              axisLine={{ stroke: "var(--color-line-strong)" }}
              tick={{ fill: "var(--color-muted)", fontSize: 12 }}
              tickMargin={8}
            />
            <YAxis
              width={56}
              tickLine={false}
              axisLine={false}
              ticks={steps}
              domain={[0, steps.at(-1)!]}
              tickFormatter={shortInr}
              tick={{ fill: "var(--color-muted)", fontSize: 12 }}
            />
            <Tooltip cursor={{ fill: "var(--color-canvas)" }} content={<Tip />} />
            <Bar
              dataKey="gst"
              fill="var(--color-accent)"
              maxBarSize={24}
              radius={[4, 4, 0, 0]}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
      {/* The same numbers for screen readers. */}
      <table className="sr-only">
        <caption>GST by month, approved invoices only</caption>
        <tbody>
          {data.map(({ name, gst }) => (
            <tr key={name}>
              <th scope="row">{name}</th>
              <td>{inr(gst)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

function Tip({
  active,
  label,
  payload,
}: {
  active?: boolean;
  label?: string | number;
  payload?: readonly { value?: unknown }[];
}) {
  if (!active || !payload?.[0]) return null;
  return (
    <div className="rounded-lg border border-line bg-surface px-3 py-2 shadow-raised">
      <p className="text-muted">{label}</p>
      <p className="amount font-semibold">{inr(Number(payload[0].value))}</p>
    </div>
  );
}
