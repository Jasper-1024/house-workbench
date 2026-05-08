export const DECISION_TAG_OPTIONS = [
  { code: "follow", label: "关注" },
  { code: "important", label: "重点" },
  { code: "sprint", label: "冲刺" }
];

export const DECISION_TAG_FILTER_OPTIONS = [
  { value: "all", label: "全部标记" },
  ...DECISION_TAG_OPTIONS.map(({ code, label }) => ({
    label,
    value: code
  }))
];

const DECISION_TAG_CODE_SET = new Set(
  DECISION_TAG_OPTIONS.map((option) => option.code)
);

export function normalizeDecisionTag(value) {
  if (typeof value !== "string") {
    return null;
  }

  const normalized = value.trim();
  return DECISION_TAG_CODE_SET.has(normalized) ? normalized : null;
}

export function resolveDecisionTagLabel(value, fallback = "未标记") {
  const normalized = normalizeDecisionTag(value);
  return (
    DECISION_TAG_OPTIONS.find((option) => option.code === normalized)?.label || fallback
  );
}

export function buildEmptyDecisionTagCounts() {
  return {
    follow: 0,
    important: 0,
    sprint: 0
  };
}

export function normalizeDecisionTagCounts(value) {
  const counts = buildEmptyDecisionTagCounts();

  DECISION_TAG_OPTIONS.forEach(({ code }) => {
    const rawCount = Number(value?.[code]);
    counts[code] = Number.isFinite(rawCount) && rawCount > 0 ? Math.trunc(rawCount) : 0;
  });

  return counts;
}

export function buildDecisionTagCountBadges(value) {
  const counts = normalizeDecisionTagCounts(value);

  return DECISION_TAG_OPTIONS.flatMap(({ code, label }) =>
    counts[code] > 0
      ? [
          {
            code,
            count: counts[code],
            label
          }
        ]
      : []
  );
}
