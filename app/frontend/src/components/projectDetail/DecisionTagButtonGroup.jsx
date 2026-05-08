import {
  DECISION_TAG_OPTIONS,
  normalizeDecisionTag
} from "../../lib/floorplanDecisionTags.js";

export function DecisionTagButtonGroup({
  ariaLabel = "户型标记",
  className = "",
  clearLabel = "未标记",
  disabled = false,
  onChange,
  value = null
}) {
  const currentValue = normalizeDecisionTag(value);
  const options = [{ code: null, label: clearLabel }, ...DECISION_TAG_OPTIONS];

  return (
    <div
      aria-label={ariaLabel}
      className={`decision-tag-group${className ? ` ${className}` : ""}`}
      role="group"
    >
      {options.map((option) => {
        const active = option.code === currentValue || (option.code === null && currentValue === null);

        return (
          <button
            aria-pressed={active}
            className={`decision-tag-button${active ? " is-active" : ""}`}
            disabled={disabled}
            key={option.code || "clear"}
            onClick={() => {
              if (!disabled) {
                if (active && option.code === null) {
                  return;
                }
                onChange?.(active ? null : option.code);
              }
            }}
            type="button"
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
