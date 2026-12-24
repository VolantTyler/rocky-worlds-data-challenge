import stories from "./data/stories.json";

const PARTS = [
  ["fits", "How it fits"],
  ["helps", "How it helps"],
  ["disagrees", "Where it disagrees"],
];

const DATA_COLOR = "#3987e5";
const CHART = { width: 420, left: 10, right: 10, top: 40, row: 42, max: 220 };

function Disclosure({ about, children }) {
  return (
    <details className="group mt-4">
      <summary className="inline-flex min-h-11 cursor-pointer list-none items-center gap-2 rounded-full border border-slate-500 px-5 py-2 text-sm font-medium text-slate-50 hover:bg-white/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-400 [&::-webkit-details-marker]:hidden">
        What does this mean?
        <span className="sr-only"> {about}</span>
        <svg viewBox="0 0 12 12" className="h-3 w-3 group-open:rotate-180" aria-hidden="true">
          <path d="M2 4l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.5" />
        </svg>
      </summary>
      <div className="mt-5 max-w-3xl space-y-4 leading-7 text-slate-300">{children}</div>
    </details>
  );
}

function Sources({ ids }) {
  return (
    <div className="text-sm">
      <p className="text-slate-400">Sources</p>
      <ul className="mt-1 space-y-1">
        {ids.map((id) => (
          <li key={id}>
            <a className="text-slate-200 underline" href={stories.sources[id].url}>
              {stories.sources[id].label}
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Parts({ story, Heading }) {
  return PARTS.map(([key, label]) => (
    <div key={key}>
      <Heading className="font-semibold text-slate-50">{label}</Heading>
      <p>{story[key]}</p>
    </div>
  ));
}

function Comparison({ comparison, target }) {
  const { width, left, right, top, row, max } = CHART;
  const measurements = [
    ...comparison.published,
    {
      label: "Rocky Worlds archive, all four",
      ppm: target.combinedDepth.ppm,
      minus: target.combinedDepth.errorPpm,
      plus: target.combinedDepth.errorPpm,
    },
    {
      label: "This project, all four",
      ppm: target.ownDepth.ppm,
      minus: target.ownDepth.errorPpm,
      plus: target.ownDepth.errorPpm,
    },
  ];
  const x = (ppm) => left + (ppm / max) * (width - left - right);
  const bottom = top + measurements.length * row;
  const describe = ({ label, ppm, minus, plus }) =>
    `${label}: ${ppm} ppm, likely range ${Math.round(ppm - minus)} to ${Math.round(ppm + plus)}`;

  return (
    <figure className="max-w-xl">
      <figcaption className="text-sm text-slate-400">
        Measured dips compared with predictions from {comparison.predictionSource}, in ppm. Lines
        show each quoted uncertainty.
      </figcaption>
      <svg
        viewBox={`0 0 ${width} ${bottom + 24}`}
        className="mt-2 w-full"
        role="img"
        aria-label={[
          ...measurements.map(describe),
          ...comparison.predictions.map(
            ({ label, low, high }) => `${label} is predicted at ${low} to ${high} ppm`,
          ),
        ].join(". ")}
      >
        {comparison.predictions.map(({ label, low, high }) => (
          <g key={label}>
            <title>{`${label}: ${low} to ${high} ppm predicted`}</title>
            <rect x={x(low)} y={top - 14} width={x(high) - x(low)} height={bottom - top + 14} fill="#1e293b" />
            <text x={(x(low) + x(high)) / 2} y={top - 22} textAnchor="middle" fontSize="12" fill="#cbd5e1">
              {label}
            </text>
          </g>
        ))}
        {[0, 50, 100, 150, 200].map((tick) => (
          <text key={tick} x={x(tick)} y={bottom + 18} textAnchor="middle" fontSize="11" fill="#94a3b8">
            {tick}
          </text>
        ))}
        <line x1={left} x2={width - right} y1={bottom} y2={bottom} stroke="#64748b" />
        {measurements.map((measurement, index) => {
          const y = top + index * row + 24;
          return (
            <g key={measurement.label}>
              <title>{describe(measurement)}</title>
              <rect x={left} y={y - 24} width={width - left - right} height={row} fill="transparent" />
              <text x={left} y={y - 12} fontSize="12" fill="#f1f5f9">
                {measurement.label}
              </text>
              <line
                x1={x(measurement.ppm - measurement.minus)}
                x2={x(measurement.ppm + measurement.plus)}
                y1={y}
                y2={y}
                stroke={DATA_COLOR}
                strokeWidth="2"
              />
              <circle cx={x(measurement.ppm)} cy={y} r="5" fill={DATA_COLOR} />
              <text x={x(measurement.ppm + measurement.plus) + 6} y={y + 4} fontSize="12" fill="#f1f5f9">
                {measurement.ppm}
              </text>
            </g>
          );
        })}
      </svg>
    </figure>
  );
}

export function OverviewStory() {
  const { headline, chapters, sources } = stories.overview;
  return (
    <Disclosure about="The story of this project">
      <h2 className="text-xl font-semibold text-slate-50">{headline}</h2>
      {chapters.map(({ heading, text }) => (
        <div key={heading}>
          <h3 className="font-semibold text-slate-50">{heading}</h3>
          <p>{text}</p>
        </div>
      ))}
      <Sources ids={sources} />
    </Disclosure>
  );
}

export function TargetStory({ target }) {
  const story = stories.targets[target.id];
  if (!story) return null;
  return (
    <Disclosure about={target.name}>
      <h3 className="text-xl font-semibold text-slate-50">{story.headline}</h3>
      {story.story.map((paragraph) => (
        <p key={paragraph}>{paragraph}</p>
      ))}
      {story.comparison && target.combinedDepth && target.ownDepth && (
        <Comparison comparison={story.comparison} target={target} />
      )}
      <Parts story={story} Heading="h4" />
      <Sources ids={story.sources} />
    </Disclosure>
  );
}

export function EclipseStory({ targetId, eclipse, label }) {
  const story = stories.eclipses[targetId]?.[eclipse.id];
  if (!story) return null;
  return (
    <Disclosure about={label}>
      <h4 className="text-lg font-semibold text-slate-50">{story.headline}</h4>
      <p className="text-sm text-slate-400">Observed {story.date}</p>
      <p>{story.story}</p>
      <Parts story={story} Heading="h5" />
      <Sources ids={story.sources} />
    </Disclosure>
  );
}
