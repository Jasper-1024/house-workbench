import { formatProjectFinishDisplay } from "../lib/projectFinishDisplay.js";
import { buildProjectSalesHeadline } from "../lib/projectBuildingSummary.js";
import { buildDecisionTagCountBadges } from "../lib/floorplanDecisionTags.js";
import { buildProjectMetroSummary } from "../lib/projectTransitSummary.js";

function renderValue(value, fallback = "未提供") {
  if (value === null || value === undefined || value === "") {
    return fallback;
  }

  return String(value);
}

export function ProjectResultsList({
  collapsed = false,
  collapsible = false,
  onSelectProject,
  onToggleCollapsed,
  projects,
  selectedProjectId,
  totalCount
}) {
  const toggleLabel = collapsed ? "展开结果列表" : "收起结果列表";

  return (
    <section
      className={`results-panel${collapsible ? " results-panel--collapsible" : ""}${
        collapsed ? " results-panel--collapsed" : ""
      }`}
      aria-label="项目结果列表"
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
              <p className="results-panel__eyebrow">结果列表</p>
              <h2>命中项目</h2>
            </div>
            <p className="results-panel__meta">
              {projects.length} / {totalCount} 个项目
            </p>
          </div>

          {projects.length === 0 ? (
            <div className="results-empty" role="status">
              <strong>当前筛选结果为空</strong>
              <p>调整区域、销售状态、交付年份或单价范围后再试。</p>
            </div>
          ) : (
            <div className="results-list">
              {projects.map((project) => {
                const selected = project.project_id === selectedProjectId;
                const projectSalesHeadline = buildProjectSalesHeadline(project);
                const metroSummary = buildProjectMetroSummary(project);
                const decisionTagBadges = buildDecisionTagCountBadges(
                  project.decision_tag_counts
                );

                return (
                  <button
                    className={`result-card${selected ? " is-selected" : ""}`}
                    key={project.project_id}
                    onClick={() => {
                      onSelectProject(project);
                    }}
                    type="button"
                  >
                    <div className="result-card__header">
                      <p className="result-card__district">
                        {renderValue(project.district)}
                      </p>
                      <span className="result-card__status">
                        {renderValue(project.sale_status)}
                      </span>
                    </div>
                    <h3>{renderValue(project.display_name)}</h3>
                    <p className="result-card__address">
                      {renderValue(project.address)}
                    </p>
                    {decisionTagBadges.length > 0 ? (
                      <div className="result-card__decision-tags">
                        {decisionTagBadges.map((badge) => (
                          <span className="decision-tag-count-chip" key={badge.code}>
                            {badge.label} {badge.count}
                          </span>
                        ))}
                      </div>
                    ) : null}
                    <dl className="result-card__meta">
                      <div className="result-card__meta-item result-card__meta-item--price">
                        <dt>单价</dt>
                        <dd className="result-card__meta-value">
                          {renderValue(project.price_unit_text)}
                        </dd>
                      </div>
                      <div className="result-card__meta-item result-card__meta-item--sales">
                        <dt>成交率</dt>
                        <dd className="result-card__meta-value result-card__meta-value--compact">
                          {projectSalesHeadline}
                        </dd>
                      </div>
                      <div className="result-card__meta-item result-card__meta-item--finish">
                        <dt>交付</dt>
                        <dd className="result-card__meta-value">
                          {renderValue(formatProjectFinishDisplay(project))}
                        </dd>
                      </div>
                      <div className="result-card__meta-item result-card__meta-item--metro">
                        <dt>地铁</dt>
                        <dd className="result-card__meta-value result-card__meta-value--compact">
                          {renderValue(metroSummary, "")}
                        </dd>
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
