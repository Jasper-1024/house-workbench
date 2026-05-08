export function ProjectNotesSection({
  canEditProjectNotes,
  displayedProjectNotes,
  isEditing,
  newProjectNoteBody,
  onCreateProjectNote,
  onNewProjectNoteBodyChange,
  onProjectNoteDraftChange,
  onToggleDeletedProjectNote,
  project,
  projectNoteInputsDisabled,
  renderValue
}) {
  if (!(displayedProjectNotes.length > 0 || canEditProjectNotes)) {
    return null;
  }

  return (
    <section className="detail-section project-notes-section" aria-label="楼盘笔记">
      <div className="detail-section__header">
        <div>
          <h3>楼盘笔记</h3>
        </div>
      </div>

      {displayedProjectNotes.length > 0 ? (
        <div className="project-note-list">
          {displayedProjectNotes.map((noteDraft, noteIndex) => (
            <article
              className={`project-note-card${isEditing ? " is-editing" : ""}${isEditing ? " project-note-card--editable" : " project-note-card--readonly"}`}
              key={noteDraft?.draftId || noteDraft?.note_id || `project-note-${noteIndex}`}
            >
              {isEditing ? (
                <div className="project-note-card__header">
                  <strong>{`笔记 ${noteIndex + 1}`}</strong>
                  {noteDraft?.note_id ? (
                    <button
                      aria-label={`删除楼盘笔记 ${noteIndex + 1}`}
                      className="detail-card__tool-button detail-card__tool-button--danger"
                      disabled={projectNoteInputsDisabled}
                      onClick={() => {
                        onToggleDeletedProjectNote(noteDraft.note_id);
                      }}
                      type="button"
                    >
                      删除
                    </button>
                  ) : null}
                </div>
              ) : null}
              {isEditing ? (
                <textarea
                  aria-label={`编辑楼盘笔记 ${noteIndex + 1}`}
                  className="detail-card__textarea"
                  disabled={projectNoteInputsDisabled}
                  onChange={(event) => {
                    onProjectNoteDraftChange(
                      noteDraft.draftId || noteDraft.note_id,
                      "body",
                      event.target.value
                    );
                  }}
                  rows={3}
                  value={noteDraft.body}
                />
              ) : (
                <p className="project-note-card__body">{renderValue(noteDraft.body)}</p>
              )}
            </article>
          ))}
        </div>
      ) : (
        <p className="detail-inline-note">当前还没有楼盘笔记。</p>
      )}

      {canEditProjectNotes ? (
        <div className="project-note-composer">
          <textarea
            aria-label="新增楼盘笔记"
            className="detail-card__textarea"
            disabled={projectNoteInputsDisabled || !project?.project_id}
            onChange={(event) => {
              onNewProjectNoteBodyChange(event.target.value);
            }}
            placeholder="补充楼盘整体判断、现场共性观察等…"
            rows={2}
            value={newProjectNoteBody}
          />
          <div className="project-note-composer__actions">
            <button
              aria-label="添加楼盘笔记"
              className="detail-card__tool-button"
              disabled={
                projectNoteInputsDisabled ||
                !project?.project_id ||
                newProjectNoteBody.trim().length === 0
              }
              onClick={() => {
                void onCreateProjectNote();
              }}
              type="button"
            >
              添加笔记
            </button>
            <p className="detail-inline-note">
              {isEditing
                ? "已有笔记的修改与删除会在点击顶部“保存”后落盘。"
                : "可直接追加新笔记；修改已有笔记请先进入编辑模式。"}
            </p>
          </div>
        </div>
      ) : null}
    </section>
  );
}
