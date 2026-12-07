import { useState, useEffect } from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  LineChart,
  Line,
  CartesianGrid,
} from 'recharts';
import { api } from '../api/client';
import { subscribeStoreUpdated } from '../utils/mockSync';
import { IncidentMap } from '../components/MapView';
import { CATEGORIES, CATEGORY_LABELS, SEVERITIES } from '../types/urbanpulse';

const SC: any = {
  Critical: '#DC2626',
  High: '#F97316',
  Medium: '#2563EB',
  Low: '#94A3B8',
};

const SHORT_LABELS: Record<string, string> = {
  road_damage: 'Road',
  garbage_sanitation: 'Garbage',
  streetlight_electrical: 'Streetlight',
  water_supply: 'Water',
  drainage_flooding: 'Drainage',
  other: 'Other',
};

export default function Analytics() {
  const [d, setD] = useState<any[]>([]);
  const [c, setC] = useState('');

  useEffect(() => {
    const load = () => api.incidents({}).then(setD);
    load();
    return subscribeStoreUpdated(load);
  }, []);

  const v = d.filter((i) => !c || i.category === c);
  const cat = CATEGORIES.map((k) => ({
    name: SHORT_LABELS[k] || CATEGORY_LABELS[k].split(' ')[0],
    count: d.filter((i) => i.category === k).length,
  }));
  const sev = SEVERITIES.map((s) => ({
    name: s,
    value: d.filter((i) => i.severity === s).length,
  }));
  const day: any = {};
  d.forEach((i) => {
    const k = i.created_at.slice(5, 10);
    day[k] = (day[k] || 0) + (i.reports?.length || 1);
  });
  const vol = Object.entries(day)
    .sort()
    .map(([k, n]) => ({ day: k, n }));

  return (
    <div className="space-y-4 max-w-6xl mx-auto">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl sm:text-2xl font-bold mr-auto">Map &amp; analytics</h1>
        <select
          aria-label="Category"
          className="inp w-full sm:!w-auto"
          value={c}
          onChange={(e) => setC(e.target.value)}
        >
          <option value="">All categories</option>
          {CATEGORIES.map((k) => (
            <option key={k} value={k}>
              {CATEGORY_LABELS[k]}
            </option>
          ))}
        </select>
      </div>

      <div className="card p-2 h-[20rem] sm:h-[26rem]">
        <div className="h-full rounded-lg overflow-hidden">
          <IncidentMap items={v} />
        </div>
      </div>

      <div className="flex flex-wrap gap-3 sm:gap-4 text-xs">
        {[
          ['#DC2626', 'Critical / urgent'],
          ['#F97316', 'High'],
          ['#2563EB', 'Medium'],
          ['#94A3B8', 'Low'],
        ].map(([k, l]) => (
          <span key={l} className="flex items-center gap-1.5">
            <i className="w-2.5 h-2.5 rounded-full" style={{ background: k }} />
            {l}
          </span>
        ))}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="card p-4">
          <h2 className="font-bold text-sm mb-2">Category distribution</h2>
          <div className="h-56">
            <ResponsiveContainer>
              <BarChart data={cat} margin={{ top: 8, right: 8, left: -20, bottom: 18 }}>
                <XAxis
                  dataKey="name"
                  interval={0}
                  angle={-25}
                  textAnchor="end"
                  height={48}
                  tick={{ fontSize: 10, fill: '#475569' }}
                />
                <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#2563EB" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-4">
          <h2 className="font-bold text-sm mb-2">Severity breakdown</h2>
          <div className="h-56">
            <ResponsiveContainer>
              <PieChart>
                <Pie data={sev} dataKey="value" nameKey="name" innerRadius={45} outerRadius={75}>
                  {sev.map((s) => (
                    <Cell key={s.name} fill={SC[s.name]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-4">
          <h2 className="font-bold text-sm mb-2">Daily ingestion volume</h2>
          <div className="h-56">
            <ResponsiveContainer>
              <LineChart data={vol} margin={{ top: 8, right: 8, left: -20, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="day" tick={{ fontSize: 10 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                <Tooltip />
                <Line dataKey="n" stroke="#16A34A" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}
