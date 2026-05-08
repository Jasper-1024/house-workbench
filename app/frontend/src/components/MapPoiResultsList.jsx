function renderValue(value, fallback = "未提供") {
  if (value === null || value === undefined || value === "") {
    return fallback;
  }

  return String(value);
}

export function MapPoiResultsList({
  activeQuery = "",
  collapsed = false,
  collapsible = false,
  error = null,
  loading = false,
  onSelectResult,
  scopeLabel = "地图",
  scopeLimited = false,
  onToggleCollapsed,
  results = [],
  selectedResultId = null
}) {
  const toggleLabel = collapsed ? "展开地图搜索结果列表" : "收起地图搜索结果列表";
  const resolvedScopeLabel = String(scopeLabel || "地图").trim() || "地图";
  const scopeHeadline = activeQuery ? `${resolvedScopeLabel} · ${activeQuery}` : "临时 POI 结果";
  const loadingTitle = scopeLimited
    ? `正在搜索${resolvedScopeLabel}地图`
    : "正在搜索地图 POI";
  const emptyTitle = scopeLimited
    ? `${resolvedScopeLabel}范围内没有命中`
    : "当前查询没有命中";

  return (
    <section
      className={`results-panel${collapsible ? " results-panel--collapsible" : ""}${
        collapsed ? " results-panel--collapsed" : ""
      }`}
      aria-label="地图搜索结果列表"
    >
      {collapsible ? (
        <button
          aria-label={toggleLabel}
          className={`results-panel__collapse${collapsed ? " is-collapsed" : ""}`}
          onClick={onToggleCollapsed}
          type="button"
        >
          <span className="results-panel__collapse-icon" aria-hidden="true" />
        </button>
      ) : null}

      {collapsed ? null : (
        <>
          <div className="results-panel__header">
            <div>
              <p className="results-panel__eyebrow">地图搜索</p>
              <h2>{scopeHeadline}</h2>
            </div>
            <p className="results-panel__meta">
              {loading ? "搜索中…" : `${results.length} 个结果`}
            </p>
          </div>

          {error ? (
            <div className="results-empty" role="status">
              <strong>地图搜索失败</strong>
              <p>{error.message || String(error)}</p>
            </div>
          ) : loading ? (
            <div className="results-empty" role="status">
              <strong>{loadingTitle}</strong>
              <p>当前不会写入数据库，只保留这一轮临时结果。</p>
            </div>
          ) : results.length === 0 ? (
            <div className="results-empty" role="status">
              <strong>{emptyTitle}</strong>
              <p>换一个更具体的学校、医院、地铁站或地标名称再试。</p>
            </div>
          ) : (
            <div className="results-list">
              {results.map((result) => {
                const selected = result.id === selectedResultId;

                return (
                  <button
                    className={`result-card result-card--poi${selected ? " is-selected" : ""}`}
                    key={result.id}
                    onClick={() => {
                      onSelectResult(result);
                    }}
                    type="button"
                  >
                    <div className="result-card__header">
                      <p className="result-card__district">
                        {renderValue(result.district || result.cityname, "未提供")}
                      </p>
                      <span className="result-card__status">
                        {renderValue(result.type, "地图结果")}
                      </span>
                    </div>
                    <h3>{renderValue(result.name)}</h3>
                    <p className="result-card__address">
                      {renderValue(result.address, "高德未返回详细地址")}
                    </p>
                    <dl className="result-card__meta">
                      <div>
                        <dt>城市</dt>
                        <dd>{renderValue(result.cityname, "未提供")}</dd>
                      </div>
                      <div>
                        <dt>区县</dt>
                        <dd>{renderValue(result.district, "未提供")}</dd>
                      </div>
                    </dl>
                  </button>
                );
              })}
            </div>
          )}
        </>
      )}
    </section>
  );
}
