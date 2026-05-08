export function ProjectFilterBar({
  filters,
  filterOptions,
  onChangeFilter,
  onResetFilters,
  variant = "card"
}) {
  const toolbar = variant === "toolbar";

  return (
    <section
      className={`filter-bar${toolbar ? " filter-bar--toolbar" : ""}`}
      aria-label="项目筛选"
    >
      {toolbar ? null : (
        <div className="filter-bar__header">
          <div>
            <p className="filter-bar__eyebrow">结果集优先</p>
            <h2>筛选条件</h2>
          </div>
          <button className="filter-bar__reset" onClick={onResetFilters} type="button">
            清空筛选
          </button>
        </div>
      )}

      <div className="filter-grid">
        <label className="filter-field">
          <span>区域</span>
          <select
            name="district"
            onChange={(event) => {
              onChangeFilter("district", event.target.value);
            }}
            value={filters.district}
          >
            <option value="all">全部区域</option>
            {filterOptions.districts.map((district) => (
              <option key={district} value={district}>
                {district}
              </option>
            ))}
          </select>
        </label>

        <label className="filter-field">
          <span>销售状态</span>
          <select
            name="saleStatus"
            onChange={(event) => {
              onChangeFilter("saleStatus", event.target.value);
            }}
            value={filters.saleStatus}
          >
            <option value="all">全部状态</option>
            {filterOptions.saleStatuses.map((saleStatus) => (
              <option key={saleStatus} value={saleStatus}>
                {saleStatus}
              </option>
            ))}
          </select>
        </label>

        <label className="filter-field">
          <span>户型标记</span>
          <select
            name="decisionTag"
            onChange={(event) => {
              onChangeFilter("decisionTag", event.target.value);
            }}
            value={filters.decisionTag}
          >
            {filterOptions.decisionTags.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>

        <label className="filter-field">
          <span>交付年份</span>
          <select
            name="finishYear"
            onChange={(event) => {
              onChangeFilter("finishYear", event.target.value);
            }}
            value={filters.finishYear}
          >
            <option value="all">全部年份</option>
            {filterOptions.finishYears.map((finishYear) => (
              <option key={finishYear} value={String(finishYear)}>
                {finishYear}
              </option>
            ))}
          </select>
        </label>

        <label className="filter-field filter-field--price">
          <span>单价下限</span>
          <input
            inputMode="numeric"
            name="priceUnitMin"
            onChange={(event) => {
              onChangeFilter("priceUnitMin", event.target.value);
            }}
            placeholder="例如 30000"
            type="number"
            value={filters.priceUnitMin}
          />
        </label>

        <label className="filter-field filter-field--price">
          <span>单价上限</span>
          <input
            inputMode="numeric"
            name="priceUnitMax"
            onChange={(event) => {
              onChangeFilter("priceUnitMax", event.target.value);
            }}
            placeholder="例如 45000"
            type="number"
            value={filters.priceUnitMax}
          />
        </label>

        {toolbar ? (
          <button className="filter-bar__reset filter-bar__reset--toolbar" onClick={onResetFilters} type="button">
            清空
          </button>
        ) : null}
      </div>
    </section>
  );
}
