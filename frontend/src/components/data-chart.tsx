"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card, EmptyState } from "@/components/ui";

const colors = ["#0f766e", "#2563eb", "#d97706", "#e11d48", "#64748b", "#7c3aed"];

export function DistributionChart({
  title,
  description,
  data,
  kind = "bar",
}: {
  title: string;
  description: string;
  data: Array<{ name: string; value: number }>;
  kind?: "bar" | "pie";
}) {
  const available = data.filter((item) => item.value > 0);
  return (
    <Card title={title} description={description}>
      {available.length === 0 ? (
        <EmptyState
          title="No chart data yet"
          description="Create or load supported backend records to populate this chart."
        />
      ) : (
        <div className="h-72 w-full" data-testid="distribution-chart">
          <ResponsiveContainer width="100%" height="100%">
            {kind === "pie" ? (
              <PieChart>
                <Pie data={available} dataKey="value" nameKey="name" outerRadius={95}>
                  {available.map((item, index) => (
                    <Cell key={item.name} fill={colors[index % colors.length]} />
                  ))}
                </Pie>
                <Tooltip />
                <Legend />
              </PieChart>
            ) : (
              <BarChart data={available} margin={{ left: 8, right: 8 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="name" fontSize={12} tickLine={false} axisLine={false} />
                <YAxis allowDecimals={false} fontSize={12} tickLine={false} axisLine={false} />
                <Tooltip />
                <Bar dataKey="value" fill="#0f766e" radius={[5, 5, 0, 0]} />
              </BarChart>
            )}
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  );
}
