import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { HttpAgent } from "@ag-ui/client";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { resolveCopilotRunUrl } from "../lib/copilotApi.js";
import {
  deleteCopilotSession,
  fetchCopilotSession,
  fetchCopilotSessions
} from "../lib/copilotSessionsApi.js";
import {
  ensureCopilotThreadId,
  persistCopilotThreadId,
  resetCopilotThreadId
} from "../lib/copilotThreadId.js";

const RUN_ABORT_MESSAGES = new Set([
  "Fetch is aborted",
  "signal is aborted without reason",
  "component unmounted"
]);

function renderOverlay(children, { portal } = {}) {
  if (!portal || typeof document === "undefined") {
    return children;
  }

  return createPortal(children, document.body);
}

function generateMessageId(role) {
  if (typeof globalThis.crypto?.randomUUID === "function") {
    return `${role}:${globalThis.crypto.randomUUID()}`;
  }

  return `${role}:${Date.now()}:${Math.random().toString(16).slice(2)}`;
}

function normalizeMessageContent(content) {
  if (typeof content === "string") {
    return content;
  }

  if (!Array.isArray(content)) {
    return "";
  }

  return content
    .map((part) => {
      if (!part || typeof part !== "object") {
        return "";
      }
      if (part.type !== "text") {
        return "";
      }
      return String(part.text || "");
    })
    .filter(Boolean)
    .join("\n");
}

function findMessageIndexById(messages, messageId) {
  return messages.findIndex((message) => message?.id === messageId);
}

function findTurnBounds(messages, messageIndex) {
  let start = 0;
  for (let index = messageIndex; index >= 0; index -= 1) {
    if (messages[index]?.role === "user") {
      start = index;
      break;
    }
  }

  let end = messages.length;
  for (let index = messageIndex + 1; index < messages.length; index += 1) {
    if (messages[index]?.role === "user") {
      end = index;
      break;
    }
  }

  return { start, end };
}

function findTimelineMessageItemIndex(timelineItems, messageId) {
  return timelineItems.findIndex(
    (item) => item?.type === "message" && item?.messageId === messageId
  );
}

function findReasoningInsertIndex(timelineItems, messages, messageIndex) {
  const { start, end } = findTurnBounds(messages, messageIndex);
  for (let index = start; index < end; index += 1) {
    if (messages[index]?.role !== "assistant") {
      continue;
    }

    const timelineIndex = findTimelineMessageItemIndex(timelineItems, messages[index]?.id);
    if (timelineIndex >= 0) {
      return timelineIndex;
    }
  }

  return timelineItems.length;
}

function findMessageInsertIndex(timelineItems, messages, messageId) {
  const messageIndex = findMessageIndexById(messages, messageId);
  if (messageIndex < 0) {
    return timelineItems.length;
  }

  const role = messages[messageIndex]?.role;
  if (role === "reasoning") {
    return findReasoningInsertIndex(timelineItems, messages, messageIndex);
  }

  return timelineItems.length;
}

function orderMessagesForTranscript(messages) {
  const normalizedMessages = Array.isArray(messages) ? messages : [];
  const orderedMessages = [];
  let currentTurn = [];

  const flushTurn = () => {
    if (currentTurn.length === 0) {
      return;
    }

    const users = currentTurn.filter((message) => message?.role === "user");
    const reasoning = currentTurn.filter((message) => message?.role === "reasoning");
    const assistants = currentTurn.filter((message) => message?.role === "assistant");
    const others = currentTurn.filter(
      (message) =>
        message?.role !== "user" &&
        message?.role !== "reasoning" &&
        message?.role !== "assistant"
    );
    orderedMessages.push(...users, ...reasoning, ...assistants, ...others);
    currentTurn = [];
  };

  for (const message of normalizedMessages) {
    if (message?.role === "user" && currentTurn.length > 0) {
      flushTurn();
    }
    currentTurn.push(message);
  }
  flushTurn();

  return orderedMessages;
}

function isEnabledFlag(value) {
  if (value === true) {
    return true;
  }
  const raw = String(value ?? "").trim().toLowerCase();
  return raw === "1" || raw === "true" || raw === "yes";
}

function isAbortLikeError(error) {
  if (!error) {
    return false;
  }

  if (error?.name === "AbortError") {
    return true;
  }

  const message = String(error?.message ?? error).trim();
  return RUN_ABORT_MESSAGES.has(message);
}

function isEnterLikeEvent(event) {
  const key = String(event?.key ?? "");
  const code = String(event?.code ?? "");
  const numericCode =
    event?.which ??
    event?.keyCode ??
    event?.nativeEvent?.which ??
    event?.nativeEvent?.keyCode ??
    null;

  return (
    key === "Enter" ||
    key === "LineFeed" ||
    code === "Enter" ||
    code === "NumpadEnter" ||
    numericCode === 13 ||
    numericCode === 10
  );
}

function isLineBreakShortcut(event) {
  const numericCode =
    event?.which ??
    event?.keyCode ??
    event?.nativeEvent?.which ??
    event?.nativeEvent?.keyCode ??
    null;

  return Boolean(
    event?.shiftKey ||
    event?.ctrlKey ||
    event?.metaKey ||
      event?.nativeEvent?.shiftKey ||
      event?.nativeEvent?.ctrlKey ||
      event?.nativeEvent?.metaKey ||
      numericCode === 10
  );
}

function normalizeStatusEventValue(value) {
  if (!value || typeof value !== "object") {
    return null;
  }

  const label = typeof value.label === "string" ? value.label.trim() : "";
  if (!label) {
    return null;
  }

  return {
    label,
    phase: typeof value.phase === "string" ? value.phase : null,
    state: typeof value.state === "string" ? value.state : "running"
  };
}

const DRAFT_ONLY_ACTION_TYPES = new Set([
  "project_edit_enter",
  "project_draft_patch",
  "project_draft_point_set"
]);

const SCENE_ACTION_TYPES = new Set([
  "scene_open",
  "scene_create",
  "scene_member_add",
  "scene_member_remove",
  "scene_weight_update",
  "scene_score_update",
  "scene_notes_update",
  "scene_export",
  "floorplan_decision_tag_update"
]);

function summarizeSceneActionStatus(actions) {
  const appliedSceneActions = (Array.isArray(actions) ? actions : []).filter((action) =>
    SCENE_ACTION_TYPES.has(String(action?.type || "").trim())
  );
  if (appliedSceneActions.length === 0) {
    return null;
  }

  if (appliedSceneActions.length > 1) {
    return "已应用并保存场景更新";
  }

  const action = appliedSceneActions[0];
  const type = String(action?.type || "").trim();
  switch (type) {
    case "scene_open":
      return `已切换到场景「${action?.scene_name || action?.scene_id || "当前场景"}」`;
    case "scene_create":
      return `已创建场景「${action?.scene_name || action?.scene_id || "新场景"}」`;
    case "scene_member_add":
      return `已添加 ${Array.isArray(action?.floorplan_ids) ? action.floorplan_ids.length : 0} 个户型到场景`;
    case "scene_member_remove":
      return `已从场景移除 ${Array.isArray(action?.floorplan_ids) ? action.floorplan_ids.length : 0} 个户型`;
    case "scene_weight_update":
      return "已保存场景权重";
    case "scene_score_update":
      return "已保存场景评分";
    case "scene_notes_update":
      return "已保存场景备注";
    case "scene_export":
      return "已导出场景报告";
    case "floorplan_decision_tag_update":
      return "已保存户型标签";
    default:
      return "已应用并保存场景更新";
  }
}

export function CopilotOverlay({
  env = import.meta.env,
  mode = null,
  open = false,
  runForwardedProps = null,
  scopeLabel = null,
  variant = "overlay",
  onClearMapOverlays = null,
  onClose = null,
  onMapAction = null,
  onUiAction = null,
  onRequestMode = null,
  storage = null
}) {
  const copilotEnabled = isEnabledFlag(env?.VITE_COPILOT_ENABLED);
  const runUrl = useMemo(() => resolveCopilotRunUrl(env), [env]);
  const [threadId, setThreadId] = useState(() =>
    ensureCopilotThreadId({ storage })
  );
  const agentRef = useRef(null);
  const activeAssistantMessageIdRef = useRef(null);
  const [historyMessages, setHistoryMessages] = useState([]);
  const [historyError, setHistoryError] = useState(null);
  const [restoring, setRestoring] = useState(false);
  const [sessions, setSessions] = useState([]);
  const [sessionsLoading, setSessionsLoading] = useState(false);
  const [sessionsError, setSessionsError] = useState(null);
  const [panelView, setPanelView] = useState("chat");
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [running, setRunning] = useState(false);
  const [timelineItems, setTimelineItems] = useState([]);
  const [error, setError] = useState(null);
  const [expandedReasoningIds, setExpandedReasoningIds] = useState(() => new Set());
  const textareaRef = useRef(null);
  const messagesRef = useRef(null);
  const seenMessageIdsRef = useRef(new Set());
  const timelineCounterRef = useRef(0);

  const appendStatusItem = (value) => {
    const nextStatus = normalizeStatusEventValue(value);
    if (!nextStatus) {
      return;
    }

    setTimelineItems((currentValue) => {
      let insertionIndex = currentValue.length;
      const activeMessageId = activeAssistantMessageIdRef.current;
      if (activeMessageId) {
        const activeIndex = currentValue.findIndex(
          (item) => item?.type === "message" && item?.messageId === activeMessageId
        );
        if (activeIndex >= 0) {
          insertionIndex = activeIndex;
        }
      }

      const previousItem = insertionIndex > 0 ? currentValue[insertionIndex - 1] : null;
      if (
        previousItem?.type === "status" &&
        previousItem.label === nextStatus.label &&
        previousItem.phase === nextStatus.phase &&
        previousItem.state === nextStatus.state
      ) {
        return currentValue;
      }

      const nextItem = insertionIndex < currentValue.length ? currentValue[insertionIndex] : null;
      if (
        nextItem?.type === "status" &&
        nextItem.label === nextStatus.label &&
        nextItem.phase === nextStatus.phase &&
        nextItem.state === nextStatus.state
      ) {
        return currentValue;
      }

      timelineCounterRef.current += 1;
      const statusItem = {
        id: `status:${timelineCounterRef.current}`,
        type: "status",
        ...nextStatus
      };

      if (insertionIndex >= currentValue.length) {
        return [...currentValue, statusItem];
      }

      const nextTimeline = [...currentValue];
      nextTimeline.splice(insertionIndex, 0, statusItem);
      return nextTimeline;
    });
  };

  const syncMessagesToTimeline = (nextMessages) => {
    const normalizedMessages = Array.isArray(nextMessages) ? nextMessages : [];
    setMessages(normalizedMessages);

    const nextMessageIds = [];
    for (const message of normalizedMessages) {
      const messageId = message?.id;
      if (!messageId || seenMessageIdsRef.current.has(messageId)) {
        continue;
      }
      nextMessageIds.push(messageId);
    }

    if (nextMessageIds.length === 0) {
      return;
    }

    for (const messageId of nextMessageIds) {
      seenMessageIdsRef.current.add(messageId);
    }

    setTimelineItems((currentValue) => {
      const nextValue = [...currentValue];
      for (const messageId of nextMessageIds) {
        timelineCounterRef.current += 1;
        const messageItem = {
          id: `message:${messageId}`,
          type: "message",
          messageId
        };
        const insertionIndex = findMessageInsertIndex(
          nextValue,
          normalizedMessages,
          messageId
        );
        if (insertionIndex >= nextValue.length) {
          nextValue.push(messageItem);
        } else {
          nextValue.splice(insertionIndex, 0, messageItem);
        }
      }
      return nextValue;
    });
  };

  const insertLineBreak = () => {
    const textarea = textareaRef.current;
    const currentValue = String(draft ?? "");

    if (!textarea) {
      setDraft(`${currentValue}\n`);
      return;
    }

    const selectionStart = textarea.selectionStart ?? currentValue.length;
    const selectionEnd = textarea.selectionEnd ?? selectionStart;
    const nextValue = `${currentValue.slice(0, selectionStart)}\n${currentValue.slice(selectionEnd)}`;

    setDraft(nextValue);

    requestAnimationFrame(() => {
      if (!textareaRef.current) {
        return;
      }
      textareaRef.current.focus();
      textareaRef.current.selectionStart = selectionStart + 1;
      textareaRef.current.selectionEnd = selectionStart + 1;
    });
  };

  const handleComposerKeyDown = (event) => {
    if (!isEnterLikeEvent(event)) {
      return;
    }

    if (event.nativeEvent?.isComposing || event.isComposing) {
      return;
    }

    event.stopPropagation();

    if (isLineBreakShortcut(event)) {
      event.preventDefault();
      insertLineBreak();
      return;
    }

    if (running) {
      event.preventDefault();
      insertLineBreak();
      return;
    }

    event.preventDefault();
    void handleSubmit();
  };

  const refreshSessions = useCallback(async ({ signal } = {}) => {
    setSessionsLoading(true);
    setSessionsError(null);
    try {
      const payload = await fetchCopilotSessions({
        env,
        fetchImpl: globalThis.fetch,
        signal
      });
      setSessions(Array.isArray(payload.items) ? payload.items : []);
    } catch (error) {
      if (isAbortLikeError(error)) {
        return;
      }
      setSessionsError(error instanceof Error ? error.message : String(error));
    } finally {
      setSessionsLoading(false);
    }
  }, [env]);

  useEffect(() => {
    if (!copilotEnabled) {
      agentRef.current = null;
      activeAssistantMessageIdRef.current = null;
      setHistoryMessages([]);
      setHistoryError(null);
      setRestoring(false);
      setSessions([]);
      setSessionsError(null);
      setSessionsLoading(false);
      setMessages([]);
      setTimelineItems([]);
      return undefined;
    }

    if (!open) {
      return undefined;
    }

    seenMessageIdsRef.current = new Set();
    timelineCounterRef.current = 0;
    activeAssistantMessageIdRef.current = null;
    setHistoryMessages([]);
    setHistoryError(null);
    setRestoring(true);
    setMessages([]);
    setTimelineItems([]);
    setExpandedReasoningIds(new Set());

    const agent = new HttpAgent({
      url: runUrl,
      threadId,
      description: "House Workbench Copilot (P0)",
      initialMessages: [],
      initialState: {}
    });
    agentRef.current = agent;
    syncMessagesToTimeline(agent.messages);

    const subscription = agent.subscribe({
      onMessagesChanged: ({ messages: nextMessages }) => {
        syncMessagesToTimeline(nextMessages);
      },
      onRunStartedEvent: () => {
        setRunning(true);
        activeAssistantMessageIdRef.current = null;
        setError(null);
        appendStatusItem({ label: "思考中", phase: "run" });
      },
      onTextMessageStartEvent: ({ event }) => {
        const nextMessageId = event?.messageId;
        if (typeof nextMessageId === "string" && nextMessageId.trim()) {
          activeAssistantMessageIdRef.current = nextMessageId.trim();
        }
        appendStatusItem({ label: "正在生成回答", phase: "answer" });
      },
      onTextMessageEndEvent: ({ event }) => {
        const messageId = event?.messageId;
        if (
          typeof messageId === "string" &&
          activeAssistantMessageIdRef.current === messageId
        ) {
          activeAssistantMessageIdRef.current = null;
        }
      },
      onCustomEvent: ({ event }) => {
        if (event?.name === "copilot_status") {
          appendStatusItem(event.value);
          return;
        }
        if (event?.name === "copilot_map_action") {
          onMapAction?.(event.value);
          return;
        }
        if (event?.name === "copilot_ui_action") {
          const payload = event.value;
          void (async () => {
            const actions = Array.isArray(payload?.actions) ? payload.actions : [];
            const containsDraftOnlyAction = actions.some((action) =>
              DRAFT_ONLY_ACTION_TYPES.has(String(action?.type || "").trim())
            );
            const containsSceneAction = actions.some((action) =>
              SCENE_ACTION_TYPES.has(String(action?.type || "").trim())
            );

            try {
              const result = await onUiAction?.(payload);
              const ok = result?.ok !== false;

              if (!result?.skipped && containsSceneAction) {
                if (ok) {
                  const sceneStatusLabel =
                    summarizeSceneActionStatus(result?.applied || actions) ||
                    "已应用并保存场景更新";
                  appendStatusItem({
                    label: sceneStatusLabel,
                    phase: "scene",
                    state: "success"
                  });
                } else {
                  const firstError =
                    Array.isArray(result?.errors) && result.errors.length > 0
                      ? result.errors[0]
                      : null;
                  const reason =
                    String(firstError?.detail || firstError?.title || "").trim() ||
                    "未知原因";
                  appendStatusItem({
                    label: `场景更新失败：${reason}`,
                    phase: "scene",
                    state: "error"
                  });
                }
              }

              if (!containsDraftOnlyAction || result?.skipped) {
                return;
              }

              const hasDraftUpdates = actions.some((action) => {
                const type = String(action?.type || "").trim();
                return type === "project_draft_patch" || type === "project_draft_point_set";
              });

              if (ok) {
                appendStatusItem({
                  label: hasDraftUpdates
                    ? "已更新草稿（未保存），请检查并点击保存落盘"
                    : "已进入编辑模式（未保存），如需落盘请点击保存",
                  phase: "draft",
                  state: "success"
                });
                return;
              }

              const firstError =
                Array.isArray(result?.errors) && result.errors.length > 0
                  ? result.errors[0]
                  : null;
              const reason =
                String(firstError?.detail || firstError?.title || "").trim() ||
                "未知原因";
              appendStatusItem({
                label: `草稿更新失败：${reason}`,
                phase: "draft",
                state: "error"
              });
            } catch (error) {
              if (containsSceneAction) {
                const message =
                  error instanceof Error ? String(error.message || error) : String(error);
                appendStatusItem({
                  label: `场景更新失败：${message}`,
                  phase: "scene",
                  state: "error"
                });
              }
              if (containsDraftOnlyAction) {
                const message =
                  error instanceof Error ? String(error.message || error) : String(error);
                appendStatusItem({
                  label: `草稿更新失败：${message}`,
                  phase: "draft",
                  state: "error"
                });
              }
            }
          })();
          return;
        }
      },
      onRunFinishedEvent: () => {
        setRunning(false);
        activeAssistantMessageIdRef.current = null;
        void refreshSessions();
      },
      onRunErrorEvent: ({ event }) => {
        setRunning(false);
        activeAssistantMessageIdRef.current = null;
        if (!isAbortLikeError(event)) {
          setError(event?.message ? String(event.message) : "copilot run failed");
        }
      }
    });

    const historyController = new AbortController();
    void (async () => {
      try {
        const payload = await fetchCopilotSession(threadId, {
          env,
          fetchImpl: globalThis.fetch,
          signal: historyController.signal
        });
        setHistoryMessages(Array.isArray(payload.messages) ? payload.messages : []);
      } catch (error) {
        if (isAbortLikeError(error)) {
          return;
        }
        if (error?.status === 404) {
          setHistoryMessages([]);
          return;
        }
        setHistoryError(error instanceof Error ? error.message : String(error));
      } finally {
        setRestoring(false);
      }
    })();

    void refreshSessions({ signal: historyController.signal });

    return () => {
      historyController.abort();
      subscription.unsubscribe();
      agentRef.current = null;
    };
  }, [copilotEnabled, env, open, refreshSessions, runUrl, threadId]);

  useEffect(() => {
    if (!open) {
      return undefined;
    }

    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        onClose?.();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [onClose, open]);

  useEffect(() => {
    const textarea = textareaRef.current;
    if (!textarea) {
      return;
    }

    const minHeight = 48;
    const maxHeight = 220;

    textarea.style.height = "auto";
    const nextHeight = Math.min(Math.max(textarea.scrollHeight, minHeight), maxHeight);
    textarea.style.height = `${nextHeight}px`;
    textarea.style.overflowY = textarea.scrollHeight > maxHeight ? "auto" : "hidden";
  }, [draft, open]);

  useEffect(() => {
    if (!open || !messagesRef.current) {
      return;
    }

    messagesRef.current.scrollTop = messagesRef.current.scrollHeight;
  }, [historyMessages, timelineItems, messages, open]);

  const handleSubmit = async () => {
    const agent = agentRef.current;
    const nextValue = String(draft || "").trim();
    if (!agent || !nextValue || running) {
      return;
    }

    setError(null);
    setDraft("");
    setRunning(true);

    agent.addMessage({
      id: generateMessageId("user"),
      role: "user",
      content: nextValue
    });
    syncMessagesToTimeline(agent.messages);

    try {
      await agent.runAgent({
        forwardedProps:
          runForwardedProps && Object.keys(runForwardedProps).length > 0
            ? runForwardedProps
            : undefined
      });
    } catch (runError) {
      if (!isAbortLikeError(runError)) {
        setError(runError instanceof Error ? runError.message : String(runError));
      }
    } finally {
      setRunning(false);
    }
  };

  const handlePrimaryAction = () => {
    const agent = agentRef.current;
    if (running) {
      if (!agent) {
        return;
      }
      appendStatusItem({ label: "正在停止", phase: "stopping" });
      agent.abortRun();
      return;
    }

    void handleSubmit();
  };

  const toggleReasoningMessage = (messageId) => {
    setExpandedReasoningIds((currentValue) => {
      const nextValue = new Set(currentValue);
      if (nextValue.has(messageId)) {
        nextValue.delete(messageId);
      } else {
        nextValue.add(messageId);
      }
      return nextValue;
    });
  };

  const messagesById = useMemo(
    () => new Map(messages.map((message) => [message?.id, message])),
    [messages]
  );

  const combinedTimelineItems = useMemo(() => {
    const historyItems = orderMessagesForTranscript(historyMessages).map(
      (message, index) => ({
        id: `history:${message?.id || index}`,
        type: "history",
        message
      })
    );
    return [...historyItems, ...timelineItems];
  }, [historyMessages, timelineItems]);

  if (!copilotEnabled) {
    return null;
  }

  if (!open) {
    return null;
  }

  const hasTranscriptItems = historyMessages.length > 0 || timelineItems.length > 0;

  const panelVariant = variant === "dock" ? "dock" : "overlay";
  const requestedMode = typeof mode === "string" ? mode : null;
  const panelMode =
    requestedMode === "sidebar" || requestedMode === "full" ? requestedMode : "full";
  const showSplitLayout = panelVariant === "dock" && panelMode === "full";

  const renderChatMessage = (message, messageKeyOverride = null) => {
    if (!message) {
      return null;
    }

    const role = message?.role || "assistant";
    const content = normalizeMessageContent(message?.content);
    const messageId = messageKeyOverride || message?.id || generateMessageId(role);

    if (role === "reasoning") {
      const expanded = expandedReasoningIds.has(messageId);
      return (
        <li
          className="copilot-chat__message copilot-chat__message--reasoning"
          key={messageId}
        >
          <div className="copilot-thinking">
            <button
              className="copilot-thinking__toggle"
              onClick={() => {
                toggleReasoningMessage(messageId);
              }}
              type="button"
            >
              <span className="copilot-thinking__badge">
                {running ? "思考中" : "思考过程"}
              </span>
              <span className="copilot-thinking__chevron" aria-hidden="true">
                {expanded ? "▾" : "▸"}
              </span>
            </button>
            {expanded ? (
              <div className="copilot-thinking__panel">
                <p className="copilot-chat__text">{content}</p>
              </div>
            ) : null}
          </div>
        </li>
      );
    }

    if (role !== "assistant" && role !== "user") {
      return null;
    }

    return (
      <li
        className={`copilot-chat__message copilot-chat__message--${role}`}
        key={messageId}
      >
        <div className="copilot-chat__bubble">
          {role === "assistant" ? (
            <div className="copilot-markdown">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{content || ""}</ReactMarkdown>
            </div>
          ) : (
            <p className="copilot-chat__text">{content}</p>
          )}
        </div>
      </li>
    );
  };

  const handleSwitchSession = (nextThreadId) => {
    if (!nextThreadId || running) {
      return;
    }

    persistCopilotThreadId(nextThreadId, { storage });
    setPanelView("chat");
    setDraft("");
    setThreadId(nextThreadId);
    setError(null);
    setHistoryError(null);
    onClearMapOverlays?.();
  };

  const handleDeleteSession = async (targetThreadId) => {
    if (!targetThreadId || running) {
      return;
    }

    setSessionsError(null);
    try {
      await deleteCopilotSession(targetThreadId, {
        env,
        fetchImpl: globalThis.fetch
      });
      await refreshSessions();
      if (targetThreadId === threadId) {
        const nextThreadId = resetCopilotThreadId({ storage });
        setPanelView("chat");
        setDraft("");
        setThreadId(nextThreadId);
        setError(null);
        setHistoryError(null);
        onClearMapOverlays?.();
      }
    } catch (error) {
      if (!isAbortLikeError(error)) {
        setSessionsError(error instanceof Error ? error.message : String(error));
      }
    }
  };

  const sessionsPanel = (
    <section className="copilot-sessions" aria-label="Copilot 历史对话">
      <header className="copilot-sessions__header">
        <h4 className="copilot-sessions__title">历史对话</h4>
        <button
          className="detail-card__tool-button"
          disabled={sessionsLoading}
          onClick={() => {
            void refreshSessions();
          }}
          type="button"
        >
          刷新
        </button>
      </header>
      {sessionsError ? (
        <p className="copilot-sessions__error" role="alert">
          {sessionsError}
        </p>
      ) : null}
      {sessionsLoading ? <p className="copilot-sessions__loading">加载中…</p> : null}
      <ol className="copilot-sessions__list">
        {sessions.map((session) => {
          const sessionThreadId = session?.thread_id;
          if (!sessionThreadId) {
            return null;
          }
          const title = session?.title || sessionThreadId;
          const preview = session?.preview || "";
          const active = sessionThreadId === threadId;
          return (
            <li
              className={`copilot-sessions__item${active ? " is-active" : ""}`}
              key={sessionThreadId}
            >
              <button
                className="copilot-sessions__select"
                disabled={running}
                onClick={() => {
                  handleSwitchSession(sessionThreadId);
                }}
                aria-label={title}
                type="button"
              >
                <span className="copilot-sessions__name">{title}</span>
                {preview ? (
                  <span className="copilot-sessions__preview">{preview}</span>
                ) : null}
              </button>
              <button
                aria-label={`删除对话 ${title}`}
                className="copilot-sessions__delete"
                disabled={running}
                onClick={(event) => {
                  event.stopPropagation();
                  void handleDeleteSession(sessionThreadId);
                }}
                type="button"
              >
                删除
              </button>
            </li>
          );
        })}
      </ol>
      {!sessionsLoading && sessions.length === 0 ? (
        <p className="copilot-sessions__empty">暂无历史对话。</p>
      ) : null}
    </section>
  );

  const chatThread = (
    <div className="copilot-overlay__thread">
      {error ? (
        <section className="copilot-overlay__error" aria-label="Copilot 错误">
          <strong>运行失败</strong>
          <p>{error}</p>
        </section>
      ) : null}

      {historyError ? (
        <section className="copilot-overlay__error" aria-label="Copilot 历史对话错误">
          <strong>恢复失败</strong>
          <p>{historyError}</p>
        </section>
      ) : null}

      <section
        className="copilot-overlay__messages"
        aria-label="Copilot 消息列表"
        ref={messagesRef}
      >
        {restoring ? (
          <div className="copilot-overlay__empty">
            <p className="copilot-overlay__empty-title">正在恢复历史对话…</p>
            <p className="copilot-overlay__empty-body">
              稍等一下，我们在加载之前的对话内容。
            </p>
          </div>
        ) : !hasTranscriptItems ? (
          <div className="copilot-overlay__empty">
            <p className="copilot-overlay__empty-title">先说一句</p>
            <p className="copilot-overlay__empty-body">
              例如：“帮我找在售、80～120㎡、单价 2.5～3.8 万的项目，并按更适合通勤的顺序整理出来。”
            </p>
          </div>
        ) : null}

        {hasTranscriptItems ? (
          <ol className="copilot-chat">
            {combinedTimelineItems.map((item) => {
              if (item.type === "status") {
                return (
                  <li className="copilot-chat__message copilot-chat__message--status" key={item.id}>
                    <div
                      className={`copilot-chat__bubble copilot-chat__bubble--status is-${item.state}`}
                      role="status"
                    >
                      <span className="copilot-overlay__status-dot" aria-hidden="true" />
                      <span>{item.label}</span>
                    </div>
                  </li>
                );
              }

              if (item.type === "history") {
                return renderChatMessage(item.message, item.id);
              }

              const message = messagesById.get(item.messageId);
              if (!message) {
                return null;
              }

              return renderChatMessage(message);
            })}
          </ol>
        ) : null}
      </section>

      <form
        className="copilot-overlay__composer"
        onSubmit={(event) => {
          event.preventDefault();
        }}
      >
        <label className="copilot-overlay__input">
          <textarea
            aria-label="Copilot 输入框"
            onChange={(event) => {
              setDraft(event.target.value);
            }}
            onKeyDownCapture={handleComposerKeyDown}
            placeholder="描述你的找房需求/楼盘名/要对比的项目…"
            ref={textareaRef}
            rows={1}
            value={draft}
          />
        </label>
        <div className="copilot-overlay__composer-bar">
          <span className="copilot-overlay__composer-hint">
            Enter 发送 · Shift+Enter 换行
          </span>
          <button
            className={`copilot-overlay__submit${running ? " is-danger" : ""}`}
            disabled={!running && String(draft || "").trim().length === 0}
            onClick={(event) => {
              event.preventDefault();
              handlePrimaryAction();
            }}
            type="button"
          >
            {running ? "终止" : "发送"}
          </button>
        </div>
      </form>
    </div>
  );

  const panelBody = (
    <>
      <header className="copilot-overlay__header">
        <div className="copilot-overlay__title">
          <p className="detail-card__eyebrow">Copilot</p>
          <h3>房产工作台助手（P0）</h3>
          <p className="copilot-overlay__meta">thread_id：{threadId}</p>
          {scopeLabel ? <p className="copilot-overlay__scope">{scopeLabel}</p> : null}
        </div>
        <div className="copilot-overlay__actions">
          {panelVariant === "dock" ? (
            panelMode === "sidebar" ? (
              <button
                className="detail-card__tool-button"
                onClick={() => {
                  onRequestMode?.("full");
                }}
                type="button"
              >
                全屏
              </button>
            ) : (
              <button
                className="detail-card__tool-button"
                onClick={() => {
                  onRequestMode?.("sidebar");
                }}
                type="button"
              >
                侧栏
              </button>
            )
          ) : null}
          {!showSplitLayout ? (
            <button
              className="detail-card__tool-button"
              disabled={running}
              onClick={() => {
                setPanelView((currentValue) =>
                  currentValue === "sessions" ? "chat" : "sessions"
                );
              }}
              type="button"
            >
              {panelView === "sessions" ? "对话" : "历史"}
            </button>
          ) : null}
          <button
            className="detail-card__tool-button"
            disabled={running}
            onClick={() => {
              const nextThreadId = resetCopilotThreadId({ storage });
              setPanelView("chat");
              setDraft("");
              setThreadId(nextThreadId);
              setError(null);
              setHistoryError(null);
              onClearMapOverlays?.();
            }}
            type="button"
          >
            新对话
          </button>
          <button
            aria-label="关闭 Copilot"
            className="detail-card__tool-button"
            onClick={() => {
              onClose?.();
            }}
            type="button"
          >
            关闭
          </button>
        </div>
      </header>

      {showSplitLayout ? (
        <div className="copilot-overlay__layout">
          <aside className="copilot-overlay__sessions">{sessionsPanel}</aside>
          {chatThread}
        </div>
      ) : panelView === "sessions" ? (
        <div className="copilot-overlay__thread">{sessionsPanel}</div>
      ) : (
        chatThread
      )}
    </>
  );

  if (panelVariant === "dock") {
    return (
      <section
        aria-label="Copilot 对话面板"
        className={`copilot-dock copilot-dock--${panelMode}`}
        role="complementary"
      >
        <div className="copilot-overlay__content">{panelBody}</div>
      </section>
    );
  }

  return renderOverlay(
    <div
      aria-label="Copilot 对话面板"
      aria-modal="true"
      className="floorplan-overlay copilot-overlay"
      onClick={() => {
        onClose?.();
      }}
      role="dialog"
    >
      <div
        className="copilot-overlay__content"
        onClick={(event) => {
          event.stopPropagation();
        }}
      >
        {panelBody}
      </div>
    </div>,
    { portal: true }
  );
}
