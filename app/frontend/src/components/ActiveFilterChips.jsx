export function ActiveFilterChips({ chips, onClearAll, onRemoveChip }) {
  if (chips.length === 0) {
    return (
      <section className="active-filters active-filters--empty" aria-label="当前筛选条件">
        <strong>当前条件</strong>
        <p>当前展示全部项目。</p>
      </section>
    );
  }

  return (
    <section className="active-filters" aria-label="当前筛选条件">
      <div className="active-filters__header">
        <strong>当前条件</strong>
        <button onClick={onClearAll} type="button">
          全部清空
        </button>
      </div>
      <div className="chip-list">
        {chips.map((chip) => (
          <button
            className="filter-chip"
            key={chip.key}
            onClick={() => {
              onRemoveChip(chip.key);
            }}
            type="button"
          >
            <span>{chip.label}</span>
            <strong>{chip.value}</strong>
          </button>
        ))}
      </div>
    </section>
  );
}
