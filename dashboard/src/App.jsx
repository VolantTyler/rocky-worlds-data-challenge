import { EclipseStory, OverviewStory, TargetStory } from "./Story.jsx";
import summary from "./data/rockyWorldsSummary.json";

const DATA_COLOR = "#3987e5";
const MODEL_COLOR = "#d95926";

const CHART = { width: 420, height: 210, left: 46, right: 10, top: 12, bottom: 34 };
const Y_LIMIT = 400;
const Y_TICKS = [-400, -200, 0, 200, 400];

const formatNumber = (value) => new Intl.NumberFormat("en-US").format(value);
const formatDepth = ({ ppm, errorPpm }) => `${ppm} ± ${errorPpm} ppm`;
const describeDepth = ({ publishedDepth, ownDepth }) =>
  publishedDepth ? `Published depth ${formatDepth(publishedDepth)}` : `Our depth ${formatDepth(ownDepth)}`;

function LightCurve({ eclipse, label }) {
  const { width, height, left, right, top, bottom } = CHART;
  const hoursMax = Math.ceil(eclipse.durationHours);
  const x = (hours) => left + (hours / hoursMax) * (width - left - right);
  const y = (ppm) =>
    top + ((Y_LIMIT - ppm) / (2 * Y_LIMIT)) * (height - top - bottom);
  const clamp = (ppm) => Math.max(-Y_LIMIT, Math.min(Y_LIMIT, ppm));
  const model = eclipse.bins
    .map((bin) => `${x(bin.hours)},${y(bin.modelPpm)}`)
    .join(" ");

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="mt-4 w-full"
      role="img"
      aria-label={`Light curve of ${label}. ${describeDepth(eclipse)}.`}
    >
      {Y_TICKS.map((tick) => (
        <g key={tick}>
          <line
            x1={left}
            x2={width - right}
            y1={y(tick)}
            y2={y(tick)}
            stroke={tick === 0 ? "#64748b" : "#1e293b"}
          />
          <text x={left - 6} y={y(tick) + 4} textAnchor="end" fontSize="11" fill="#94a3b8">
            {tick}
          </text>
        </g>
      ))}
      {Array.from({ length: hoursMax + 1 }, (_, hour) => (
        <text key={hour} x={x(hour)} y={height - 18} textAnchor="middle" fontSize="11" fill="#94a3b8">
          {hour}
        </text>
      ))}
      <text x={(left + width - right) / 2} y={height - 3} textAnchor="middle" fontSize="11" fill="#94a3b8">
        Hours since start
      </text>
      {eclipse.bins.map((bin) => (
        <g key={bin.hours}>
          <title>
            {`${bin.hours} h: ${bin.fluxPpm} ± ${bin.errorPpm} ppm (${eclipse.publishedDepth ? "team's" : "our"} model ${bin.modelPpm} ppm)`}
          </title>
          <line
            x1={x(bin.hours)}
            x2={x(bin.hours)}
            y1={y(clamp(bin.fluxPpm - bin.errorPpm))}
            y2={y(clamp(bin.fluxPpm + bin.errorPpm))}
            stroke={DATA_COLOR}
            strokeOpacity="0.5"
          />
          <circle cx={x(bin.hours)} cy={y(clamp(bin.fluxPpm))} r="4" fill={DATA_COLOR} />
          <circle cx={x(bin.hours)} cy={y(clamp(bin.fluxPpm))} r="12" fill="transparent" />
        </g>
      ))}
      <polyline
        points={model}
        fill="none"
        stroke={MODEL_COLOR}
        strokeWidth="2"
        pointerEvents="none"
      />
    </svg>
  );
}

function Legend() {
  return (
    <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-slate-300">
      <span className="flex items-center gap-2">
        <span className="h-2 w-2 rounded-full" style={{ background: DATA_COLOR }} />
        JWST data, {summary.binMinutes}-minute averages
      </span>
      <span className="flex items-center gap-2">
        <span className="h-0.5 w-5" style={{ background: MODEL_COLOR }} />
        Eclipse model, by the Rocky Worlds team unless marked as ours
      </span>
    </div>
  );
}

function EclipseCard({ eclipse, number, target }) {
  const notes = [];
  if (!eclipse.publishedDepth) {
    notes.push(
      "The archive has no depth for this eclipse yet. The brightness, cleanup and model here are our own.",
    );
  }
  if (eclipse.otherSignalPpm > 0) {
    notes.push(
      `Another signal of up to ${formatNumber(eclipse.otherSignalPpm)} ppm, such as a stellar flare, was removed.`,
    );
  }
  if (eclipse.fittedIntegrations < eclipse.integrations / 2) {
    notes.push(
      `The team's fit uses ${formatNumber(eclipse.fittedIntegrations)} of ${formatNumber(eclipse.integrations)} exposures.`,
    );
  }

  return (
    <article className="rounded-3xl border border-white/10 bg-slate-900 p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-lg font-semibold text-slate-50">Eclipse {number}</h3>
        <p className="font-mono text-sm text-slate-200">
          {eclipse.publishedDepth
            ? formatDepth(eclipse.publishedDepth)
            : `Ours: ${formatDepth(eclipse.ownDepth)}`}
        </p>
      </div>
      <LightCurve eclipse={eclipse} label={`${target.name} eclipse ${number}`} />
      {notes.map((note) => (
        <p key={note} className="mt-3 text-sm leading-6 text-slate-400">
          {note}
        </p>
      ))}
      <EclipseStory
        targetId={target.id}
        eclipse={eclipse}
        label={`${target.name} eclipse ${number}`}
      />
    </article>
  );
}

function ObservationTable({ target }) {
  return (
    <div className="mt-5 overflow-x-auto rounded-3xl border border-white/10">
      <table className="w-full min-w-[40rem] text-left text-sm">
        <thead className="text-slate-400">
          <tr>
            {["Eclipse", "Published depth", "Start (BJD_TDB)", "Length", "Cadence", "Exposures", "Missing", "Scatter"].map(
              (heading) => (
                <th key={heading} className="px-4 py-3 font-medium">
                  {heading}
                </th>
              ),
            )}
          </tr>
        </thead>
        <tbody className="text-slate-200">
          {target.eclipses.map((eclipse, index) => (
            <tr key={eclipse.id} className="border-t border-white/5">
              <td className="px-4 py-3">{index + 1}</td>
              <td className="px-4 py-3">{eclipse.publishedDepth ? formatDepth(eclipse.publishedDepth) : "Not yet"}</td>
              <td className="px-4 py-3">{eclipse.startBjdTdb.toFixed(5)}</td>
              <td className="px-4 py-3">{eclipse.durationHours} h</td>
              <td className="px-4 py-3">{eclipse.cadenceSeconds} s</td>
              <td className="px-4 py-3">{formatNumber(eclipse.integrations)}</td>
              <td className="px-4 py-3">{eclipse.missingIntegrations}</td>
              <td className="px-4 py-3">{eclipse.scatterPpm} ppm</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Target({ target }) {
  return (
    <section className="mt-12">
      <h2 className="text-3xl font-semibold tracking-tight text-white">{target.name}</h2>
      <p className="mt-2 text-slate-400">
        {target.combinedDepth
          ? `Published depth from all ${target.combinedDepth.eclipseCount} eclipses fitted together: ${formatDepth(target.combinedDepth)}.`
          : `${target.eclipses.filter((eclipse) => eclipse.publishedDepth).length} published eclipses, each fitted alone. No combined fit has been published at MAST yet.`}
      </p>
      {target.ownDepth && (
        <p className="mt-1 text-slate-200">
          Our own measurement of {target.eclipses.length} eclipses from the JWST images: {formatDepth(target.ownDepth)}.
        </p>
      )}
      <TargetStory target={target} />
      <div className="mt-5 grid items-start gap-5 lg:grid-cols-2">
        {target.eclipses.map((eclipse, index) => (
          <EclipseCard
            key={eclipse.id}
            eclipse={eclipse}
            number={index + 1}
            target={target}
          />
        ))}
      </div>
      <ObservationTable target={target} />
    </section>
  );
}

export default function App() {
  return (
    <main className="min-h-screen bg-slate-950 px-4 py-10 text-slate-200 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-6xl">
        <header>
          <p className="text-sm text-slate-400">{summary.instrument}</p>
          <h1 className="mt-2 text-4xl font-semibold tracking-tight text-white md:text-5xl">
            Rocky Worlds eclipses
          </h1>
          <p className="mt-4 max-w-3xl leading-7 text-slate-300">
            When a planet passes behind its star, its own heat disappears from the
            total. Zero on each chart is the star alone, so the height of the data
            outside the dip is the planet&apos;s glow, in parts per million (ppm).
          </p>
          <p className="mt-3 max-w-3xl leading-7 text-slate-400">
            Depths and noise corrections are the Rocky Worlds team&apos;s, from the{" "}
            <a className="text-slate-200 underline" href={summary.source}>
              public MAST archive
            </a>
            . Where this project has its own measurement, it is listed separately.
          </p>
          <OverviewStory />
          <div className="mt-6">
            <Legend />
          </div>
        </header>
        {summary.targets.map((target) => (
          <Target key={target.id} target={target} />
        ))}
      </div>
    </main>
  );
}
