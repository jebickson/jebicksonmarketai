"use client";
import { Area, AreaChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { compact, money } from "@/lib/utils";

const colors = ["#24cfa2", "#a597f6", "#f2b16a", "#63a8f8", "#ee7b99", "#7285a3", "#9ed3fc"];

export function EquityChart({ values, currency = "INR" }: { values: { time: string; value: number; benchmark: number }[]; currency?: string }) {
  return <div className="rechart" aria-label="Portfolio and benchmark equity curve">
    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
      <AreaChart data={values} margin={{ top: 10, right: 18, bottom: 2, left: 5 }}>
        <defs><linearGradient id="equity-fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#25cfa2" stopOpacity={.28}/><stop offset="100%" stopColor="#25cfa2" stopOpacity={.02}/></linearGradient></defs>
        <CartesianGrid vertical={false} stroke="var(--line)" /><XAxis dataKey="time" minTickGap={32} tick={{ fill: "var(--muted)", fontSize: 10 }} tickFormatter={value => String(value).slice(5)} />
        <YAxis tick={{ fill: "var(--muted)", fontSize: 10 }} tickFormatter={compact} domain={["auto", "auto"]} width={49} />
        <Tooltip formatter={value => money(Number(value), currency)} contentStyle={{ background: "var(--surface)", borderColor: "var(--line)", color: "var(--text)" }} />
        <Legend /><Area name="Equity" type="monotone" dataKey="value" stroke="#26cfa4" fill="url(#equity-fill)" isAnimationActive={false} /><Line name="Benchmark" type="monotone" dataKey="benchmark" stroke="#a597f6" dot={false} isAnimationActive={false} />
      </AreaChart>
    </ResponsiveContainer>
  </div>;
}

export function AllocationChart({ values, percent = false }: { values: { name: string; value: number }[]; percent?: boolean }) {
  return <div className="rechart" aria-label="Allocation chart"><ResponsiveContainer width="100%" height="100%" minWidth={0}>
    <PieChart><Pie data={values} dataKey="value" nameKey="name" innerRadius="43%" outerRadius="69%" paddingAngle={2} stroke="var(--surface)" isAnimationActive={false}>
      {values.map((row,index) => <Cell key={row.name} fill={colors[index % colors.length]} />)}
    </Pie><Tooltip formatter={value => percent ? (Number(value) * 100).toFixed(2) + "%" : money(Number(value))} contentStyle={{ background: "var(--surface)", borderColor: "var(--line)", color: "var(--text)" }} /><Legend /></PieChart>
  </ResponsiveContainer></div>;
}

export function StudyChart({ title, values, secondary = false }: {
  title: string; values: { time: string; value: number | null; signal?: number | null }[]; secondary?: boolean;
}) {
  return <div className="rechart" role="img" aria-label={title + " indicator chart"}>
    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
      <LineChart data={values} margin={{ top: 12, right: 20, bottom: 2, left: 8 }}>
        <CartesianGrid vertical={false} stroke="var(--line)" />
        <XAxis dataKey="time" minTickGap={25} tick={{ fill: "var(--muted)", fontSize: 10 }} tickFormatter={value => String(value).slice(5)} />
        <YAxis tick={{ fill: "var(--muted)", fontSize: 10 }} tickFormatter={compact} domain={title === "RSI" ? [0, 100] : ["auto", "auto"]} width={48} />
        <Tooltip formatter={value => Number(value).toFixed(3)} contentStyle={{ background: "var(--surface)", color: "var(--text)", borderColor: "var(--line)" }} />
        <Line name={title} dataKey="value" stroke="#26cfa4" dot={false} isAnimationActive={false} />
        {secondary && <Line name="Signal" dataKey="signal" stroke="#a597f6" dot={false} isAnimationActive={false} />}
      </LineChart>
    </ResponsiveContainer>
  </div>;
}
