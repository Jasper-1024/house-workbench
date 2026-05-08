import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CopilotOverlay } from "./components/CopilotOverlay.jsx";

function createMemoryStorage() {
  const data = new Map();
  return {
    getItem: (key) => (data.has(key) ? data.get(key) : null),
    setItem: (key, value) => {
      data.set(key, String(value));
    }
  };
}

const { createdAgents } = vi.hoisted(() => ({
  createdAgents: []
}));

vi.mock("@ag-ui/client", () => {
  function scheduleMicrotask(callback) {
    if (typeof queueMicrotask === "function") {
      queueMicrotask(callback);
      return;
    }
    Promise.resolve().then(callback);
  }

  class HttpAgent {
    constructor(options) {
      this.options = options;
      this.messages = Array.isArray(options?.initialMessages) ? [...options.initialMessages] : [];
      this.subscribers = new Set();
      this.pendingRun = null;
      this.asyncNotify = false;
      this.runAgent = vi.fn(this.runAgent.bind(this));
      this.abortRun = vi.fn(this.abortRun.bind(this));
      createdAgents.push(this);
    }

    subscribe(subscriber) {
      this.subscribers.add(subscriber);
      subscriber?.onMessagesChanged?.({ messages: this.messages });

      return {
        unsubscribe: () => {
          this.subscribers.delete(subscriber);
        }
      };
    }

    emit(callbackName, payload = {}) {
      for (const subscriber of this.subscribers) {
        subscriber?.[callbackName]?.(payload);
      }
    }

    notifyMessagesChanged() {
      this.emit("onMessagesChanged", { messages: this.messages });
    }

    addMessage(message) {
      this.messages = [...this.messages, message];
      if (this.asyncNotify) {
        scheduleMicrotask(() => {
          this.notifyMessagesChanged();
        });
        return;
      }
      this.notifyMessagesChanged();
    }

    setPendingRun() {
      this.pendingRun = {};
      this.pendingRun.promise = new Promise((resolve, reject) => {
        this.pendingRun.resolve = resolve;
        this.pendingRun.reject = reject;
      });
      return this.pendingRun.promise;
    }

    finishPendingRun(content = "已完成") {
      if (!this.pendingRun) {
        return;
      }

      this.emit("onTextMessageStartEvent", {
        event: { type: "TEXT_MESSAGE_START", messageId: "assistant-finish", role: "assistant" }
      });
      this.addMessage({
        id: "assistant-finish",
        role: "assistant",
        content
      });
      this.emit("onRunFinishedEvent", {
        event: { type: "RUN_FINISHED" },
        result: { final_output: content }
      });
      this.pendingRun.resolve();
      this.pendingRun = null;
    }

    emitCustomEvent(event) {
      this.emit("onCustomEvent", { event });
    }

    async runAgent() {
      this.emit("onRunStartedEvent", {
        event: { type: "RUN_STARTED" }
      });

      if (this.pendingRun) {
        return this.pendingRun.promise;
      }

      const content = [
        "下面是一个表格：",
        "",
        "| 字段 | 值 |",
        "| --- | --- |",
        "| 城市 | 天津 |"
      ].join("\n");

      this.emit("onTextMessageStartEvent", {
        event: { type: "TEXT_MESSAGE_START", messageId: "assistant-1", role: "assistant" }
      });
      this.addMessage({
        id: "assistant-1",
        role: "assistant",
        content
      });
      this.emit("onRunFinishedEvent", {
        event: { type: "RUN_FINISHED" },
        result: { final_output: content }
      });
    }

    abortRun() {
      const error = Object.assign(new Error("Fetch is aborted"), {
        name: "AbortError"
      });
      this.emit("onRunErrorEvent", { event: error });
      this.pendingRun?.reject(error);
      this.pendingRun = null;
    }
  }

  return { HttpAgent };
});

describe("CopilotOverlay", () => {
  beforeEach(() => {
    createdAgents.length = 0;
    globalThis.fetch = vi.fn(async (url) => {
      if (typeof url === "string" && url.startsWith("/api/copilot/sessions?")) {
        return {
          ok: true,
          status: 200,
          text: async () =>
            JSON.stringify({
              total: 0,
              items: []
            })
        };
      }

      if (typeof url === "string" && url.startsWith("/api/copilot/sessions/")) {
        return {
          ok: false,
          status: 404,
          text: async () =>
            JSON.stringify({
              detail: "copilot session not found"
            })
        };
      }

      return {
        ok: true,
        status: 200,
        text: async () => ""
      };
    });
  });

  it("submits on Enter and renders markdown (GFM tables) for assistant messages", async () => {
    const storage = createMemoryStorage();

    render(
      <CopilotOverlay
        env={{
          VITE_COPILOT_ENABLED: "1",
          VITE_API_BASE_URL: "/api"
        }}
        onClose={vi.fn()}
        open
        storage={storage}
      />
    );

    const input = screen.getByLabelText("Copilot 输入框");

    fireEvent.change(input, {
      target: { value: "你好" }
    });
    fireEvent.keyDown(input, { key: "Enter", code: "Enter" });

    await waitFor(() => {
      expect(createdAgents.length).toBeGreaterThan(0);
      expect(screen.getByText("你好")).toBeInTheDocument();
    });

    await waitFor(() => {
      expect(screen.getByRole("table")).toBeInTheDocument();
      expect(screen.getByText("城市")).toBeInTheDocument();
      expect(screen.getByText("天津")).toBeInTheDocument();
    });
  });

  it("renders current scene scope and forwards it with the run payload", async () => {
    const storage = createMemoryStorage();

    render(
      <CopilotOverlay
        env={{
          VITE_COPILOT_ENABLED: "1",
          VITE_API_BASE_URL: "/api"
        }}
        onClose={vi.fn()}
        open
        runForwardedProps={{
          scene_scope: {
            scene_id: "decision-scene:demo-1",
            name: "首套通勤比较"
          }
        }}
        scopeLabel="当前作用域：首套通勤比较"
        storage={storage}
      />
    );

    expect(screen.getByText("当前作用域：首套通勤比较")).toBeInTheDocument();

    const input = screen.getByLabelText("Copilot 输入框");
    fireEvent.change(input, {
      target: { value: "继续对比" }
    });
    fireEvent.keyDown(input, { key: "Enter", code: "Enter" });

    await waitFor(() => {
      expect(createdAgents[0].runAgent).toHaveBeenCalledWith(
        expect.objectContaining({
          forwardedProps: {
            scene_scope: {
              scene_id: "decision-scene:demo-1",
              name: "首套通勤比较"
            }
          }
        })
      );
    });
  });

  it("can open after being initially closed without breaking hook order", async () => {
    const storage = createMemoryStorage();

    const { rerender } = render(
      <CopilotOverlay
        env={{
          VITE_COPILOT_ENABLED: "1",
          VITE_API_BASE_URL: "/api"
        }}
        onClose={vi.fn()}
        open={false}
        storage={storage}
      />
    );

    expect(screen.queryByLabelText("Copilot 输入框")).not.toBeInTheDocument();

    rerender(
      <CopilotOverlay
        env={{
          VITE_COPILOT_ENABLED: "1",
          VITE_API_BASE_URL: "/api"
        }}
        onClose={vi.fn()}
        open
        storage={storage}
      />
    );

    expect(screen.getByLabelText("Copilot 输入框")).toBeInTheDocument();
  });

  it("inserts a newline on Shift+Enter without submitting", async () => {
    const storage = createMemoryStorage();

    render(
      <CopilotOverlay
        env={{
          VITE_COPILOT_ENABLED: "1",
          VITE_API_BASE_URL: "/api"
        }}
        onClose={vi.fn()}
        open
        storage={storage}
      />
    );

    const input = screen.getByLabelText("Copilot 输入框");

    fireEvent.change(input, {
      target: { value: "第一行" }
    });
    fireEvent.keyDown(input, { key: "Enter", code: "Enter", shiftKey: true });

    expect(createdAgents).toHaveLength(1);
    expect(createdAgents[0].messages).toHaveLength(0);
    expect(input).toHaveValue("第一行\n");
    expect(screen.queryByText("Enter 发送，Shift+Enter 换行")).not.toBeInTheDocument();
  });

  it("keeps Ctrl+Enter linefeed keycodes as newline instead of submit for compatibility", async () => {
    const storage = createMemoryStorage();

    render(
      <CopilotOverlay
        env={{
          VITE_COPILOT_ENABLED: "1",
          VITE_API_BASE_URL: "/api"
        }}
        onClose={vi.fn()}
        open
        storage={storage}
      />
    );

    const input = screen.getByLabelText("Copilot 输入框");

    fireEvent.change(input, {
      target: { value: "第二行" }
    });
    fireEvent.keyDown(input, {
      key: "LineFeed",
      code: "Enter",
      keyCode: 10,
      which: 10,
      ctrlKey: true
    });

    expect(createdAgents[0].messages).toHaveLength(0);
    expect(input).toHaveValue("第二行\n");
  });

  it("keeps the composer editable and shows a stop action while running", async () => {
    const storage = createMemoryStorage();

    render(
      <CopilotOverlay
        env={{
          VITE_COPILOT_ENABLED: "1",
          VITE_API_BASE_URL: "/api"
        }}
        onClose={vi.fn()}
        open
        storage={storage}
      />
    );

    const agent = createdAgents[0];
    agent.setPendingRun();

    const input = screen.getByLabelText("Copilot 输入框");
    fireEvent.change(input, {
      target: { value: "帮我查下河东区" }
    });
    fireEvent.keyDown(input, { key: "Enter", code: "Enter" });

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "终止" })).toBeInTheDocument();
    });

    expect(input).not.toBeDisabled();

    fireEvent.change(input, {
      target: { value: "下一条需求\n想看在售项目" }
    });
    expect(input).toHaveValue("下一条需求\n想看在售项目");

    fireEvent.click(screen.getByRole("button", { name: "终止" }));

    await waitFor(() => {
      expect(agent.abortRun).toHaveBeenCalledTimes(1);
      expect(screen.getByRole("button", { name: "发送" })).toBeInTheDocument();
    });
  });

  it("renders status text and keeps reasoning collapsed until expanded", async () => {
    const storage = createMemoryStorage();

    render(
      <CopilotOverlay
        env={{
          VITE_COPILOT_ENABLED: "1",
          VITE_API_BASE_URL: "/api"
        }}
        onClose={vi.fn()}
        open
        storage={storage}
      />
    );

    const agent = createdAgents[0];

    await act(async () => {
      agent.emitCustomEvent({
        name: "copilot_status",
        value: {
          label: "正在读取项目详情",
          phase: "tool"
        }
      });
      agent.addMessage({
        id: "reasoning-1",
        role: "reasoning",
        content: "先确认筛选条件，再决定是否调用地图工具。"
      });
    });

    expect(screen.getByRole("status")).toHaveTextContent("正在读取项目详情");
    expect(screen.queryByText("先说一句")).not.toBeInTheDocument();
    expect(
      screen.queryByText("先确认筛选条件，再决定是否调用地图工具。")
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /思考过程/ }));

    expect(
      screen.getByText("先确认筛选条件，再决定是否调用地图工具。")
    ).toBeInTheDocument();
  });

  it("keeps late reasoning before the assistant answer in the transcript", async () => {
    const storage = createMemoryStorage();

    render(
      <CopilotOverlay
        env={{
          VITE_COPILOT_ENABLED: "1",
          VITE_API_BASE_URL: "/api"
        }}
        onClose={vi.fn()}
        open
        storage={storage}
      />
    );

    const agent = createdAgents[0];

    await act(async () => {
      agent.addMessage({
        id: "assistant-before-reasoning",
        role: "assistant",
        content: "这是最终回答。"
      });
      agent.addMessage({
        id: "reasoning-after-answer",
        role: "reasoning",
        content: "这里是后到达的思考过程。"
      });
    });

    const reasoningToggle = screen.getByRole("button", { name: /思考过程/ });
    const answerText = screen.getByText("这是最终回答。");

    expect(
      reasoningToggle.compareDocumentPosition(answerText) &
        Node.DOCUMENT_POSITION_FOLLOWING
    ).toBeTruthy();
  });

  it("keeps restored reasoning before restored assistant answers", async () => {
    const storage = createMemoryStorage();
    globalThis.fetch = vi.fn(async (url) => {
      if (typeof url === "string" && url.startsWith("/api/copilot/sessions?")) {
        return {
          ok: true,
          status: 200,
          text: async () => JSON.stringify({ total: 0, items: [] })
        };
      }

      if (typeof url === "string" && url.startsWith("/api/copilot/sessions/")) {
        return {
          ok: true,
          status: 200,
          text: async () =>
            JSON.stringify({
              thread_id: "restored-thread",
              messages: [
                {
                  id: "history-answer",
                  role: "assistant",
                  content: "这是恢复出来的回答。"
                },
                {
                  id: "history-reasoning",
                  role: "reasoning",
                  content: "这是恢复出来的思考过程。"
                }
              ]
            })
        };
      }

      return { ok: true, status: 200, text: async () => "" };
    });

    render(
      <CopilotOverlay
        env={{
          VITE_COPILOT_ENABLED: "1",
          VITE_API_BASE_URL: "/api"
        }}
        onClose={vi.fn()}
        open
        storage={storage}
      />
    );

    await waitFor(() => {
      expect(screen.getByText("这是恢复出来的回答。")).toBeInTheDocument();
    });

    const reasoningToggle = screen.getByRole("button", { name: /思考过程/ });
    const answerText = screen.getByText("这是恢复出来的回答。");

    expect(
      reasoningToggle.compareDocumentPosition(answerText) &
        Node.DOCUMENT_POSITION_FOLLOWING
    ).toBeTruthy();
  });

  it("keeps step-by-step status history inside the transcript flow", async () => {
    const storage = createMemoryStorage();

    render(
      <CopilotOverlay
        env={{
          VITE_COPILOT_ENABLED: "1",
          VITE_API_BASE_URL: "/api"
        }}
        onClose={vi.fn()}
        open
        storage={storage}
      />
    );

    const agent = createdAgents[0];

    await act(async () => {
      agent.emit("onRunStartedEvent", {
        event: { type: "RUN_STARTED" }
      });
      agent.emitCustomEvent({
        name: "copilot_status",
        value: {
          label: "楼盘查询 · 执行中",
          phase: "tool",
          state: "running"
        }
      });
      agent.emitCustomEvent({
        name: "copilot_status",
        value: {
          label: "楼盘查询 · 成功",
          phase: "tool_output",
          state: "success"
        }
      });
      agent.emitCustomEvent({
        name: "copilot_status",
        value: {
          label: "高德 · maps_search_poi · 失败",
          phase: "tool_output",
          state: "error"
        }
      });
      agent.addMessage({
        id: "assistant-steps",
        role: "assistant",
        content: "这是最终回答。"
      });
    });

    const statusNodes = screen.getAllByRole("status");
    expect(statusNodes.map((node) => node.textContent)).toEqual([
      "思考中",
      "楼盘查询 · 执行中",
      "楼盘查询 · 成功",
      "高德 · maps_search_poi · 失败"
    ]);
    expect(statusNodes[2].className).toContain("is-success");
    expect(statusNodes[3].className).toContain("is-error");
    expect(screen.getByText("这是最终回答。")).toBeInTheDocument();
  });

  it("keeps status items above the streaming assistant reply", async () => {
    const storage = createMemoryStorage();

    render(
      <CopilotOverlay
        env={{
          VITE_COPILOT_ENABLED: "1",
          VITE_API_BASE_URL: "/api"
        }}
        onClose={vi.fn()}
        open
        storage={storage}
      />
    );

    const agent = createdAgents[0];

    await act(async () => {
      agent.emit("onTextMessageStartEvent", {
        event: { type: "TEXT_MESSAGE_START", messageId: "assistant-late", role: "assistant" }
      });
      agent.addMessage({
        id: "assistant-late",
        role: "assistant",
        content: "最终回答"
      });
      agent.emitCustomEvent({
        name: "copilot_status",
        value: {
          label: "楼盘查询 · 执行中",
          phase: "tool",
          state: "running"
        }
      });
    });

    const transcriptRoot = screen.getByLabelText("Copilot 消息列表");
    const transcript = transcriptRoot.querySelector("ol.copilot-chat");
    expect(transcript).not.toBeNull();
    const items = Array.from(transcript.querySelectorAll("li")).map((node) =>
      String(node.textContent || "").trim()
    );

    const replyIndex = items.findIndex((text) => text.includes("最终回答"));
    const statusIndex = items.findIndex((text) => text.includes("楼盘查询 · 执行中"));
    expect(replyIndex).toBeGreaterThan(-1);
    expect(statusIndex).toBeGreaterThan(-1);
    expect(statusIndex).toBeLessThan(replyIndex);
  });

  it("shows the user prompt before run status events", async () => {
    const storage = createMemoryStorage();

    render(
      <CopilotOverlay
        env={{
          VITE_COPILOT_ENABLED: "1",
          VITE_API_BASE_URL: "/api"
        }}
        onClose={vi.fn()}
        open
        storage={storage}
      />
    );

    const agent = createdAgents[0];
    agent.asyncNotify = true;
    agent.setPendingRun();

    const input = screen.getByLabelText("Copilot 输入框");

    fireEvent.change(input, {
      target: { value: "你好" }
    });
    fireEvent.keyDown(input, { key: "Enter", code: "Enter" });

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent("思考中");
      expect(screen.getByText("你好")).toBeInTheDocument();
    });

    const transcriptRoot = screen.getByLabelText("Copilot 消息列表");
    const transcript = transcriptRoot.querySelector("ol.copilot-chat");
    expect(transcript).not.toBeNull();
    const items = Array.from(transcript.querySelectorAll("li")).map((node) =>
      String(node.textContent || "").trim()
    );

    const userIndex = items.findIndex((text) => text.includes("你好"));
    const statusIndex = items.findIndex((text) => text.includes("思考中"));
    expect(userIndex).toBeGreaterThan(-1);
    expect(statusIndex).toBeGreaterThan(-1);
    expect(userIndex).toBeLessThan(statusIndex);
  });

  it("forwards copilot_ui_action events to onUiAction", async () => {
    const storage = createMemoryStorage();
    const onUiAction = vi.fn();

    render(
      <CopilotOverlay
        env={{
          VITE_COPILOT_ENABLED: "1",
          VITE_API_BASE_URL: "/api"
        }}
        onClose={vi.fn()}
        onUiAction={onUiAction}
        open
        storage={storage}
      />
    );

    const agent = createdAgents[0];

    await act(async () => {
      agent.emitCustomEvent({
        name: "copilot_ui_action",
        value: {
          action: "ui_workbench_apply_actions",
          action_version: 1,
          actions: [{ type: "filters_clear" }]
        }
      });
    });

    expect(onUiAction).toHaveBeenCalledWith(
      expect.objectContaining({
        action: "ui_workbench_apply_actions",
        action_version: 1
      })
    );
  });

  it("appends persisted scene status after successful scene actions", async () => {
    const storage = createMemoryStorage();
    const onUiAction = vi.fn().mockResolvedValue({
      ok: true,
      applied: [{ type: "scene_weight_update", scene_id: "decision-scene:demo-1" }],
      errors: []
    });

    render(
      <CopilotOverlay
        env={{
          VITE_COPILOT_ENABLED: "1",
          VITE_API_BASE_URL: "/api"
        }}
        onClose={vi.fn()}
        onUiAction={onUiAction}
        open
        storage={storage}
      />
    );

    const agent = createdAgents[0];

    await act(async () => {
      agent.emitCustomEvent({
        name: "copilot_ui_action",
        value: {
          action: "ui_workbench_apply_actions",
          action_version: 2,
          actions: [{ type: "scene_weight_update", weights: [] }]
        }
      });
    });

    await waitFor(() => {
      expect(screen.getByText("已保存场景权重")).toBeInTheDocument();
    });
  });

  it("restores sessions list and can switch between conversations", async () => {
    const storage = createMemoryStorage();
    storage.setItem("tj-house.copilot.threadId.v1", "session-1");

    const sessions = [
      {
        thread_id: "session-2",
        title: "对话 2",
        preview: "preview 2"
      },
      {
        thread_id: "session-1",
        title: "对话 1",
        preview: "preview 1"
      }
    ];

    globalThis.fetch = vi.fn(async (url) => {
      if (url === "/api/copilot/sessions?limit=50&offset=0") {
        return {
          ok: true,
          status: 200,
          text: async () =>
            JSON.stringify({
              total: sessions.length,
              items: sessions
            })
        };
      }

      if (url === "/api/copilot/sessions/session-1?message_limit=500") {
        return {
          ok: true,
          status: 200,
          text: async () =>
            JSON.stringify({
              thread_id: "session-1",
              messages: [
                { id: "h1", role: "user", content: "hi 1" },
                { id: "h2", role: "assistant", content: "hello 1" }
              ]
            })
        };
      }

      if (url === "/api/copilot/sessions/session-2?message_limit=500") {
        return {
          ok: true,
          status: 200,
          text: async () =>
            JSON.stringify({
              thread_id: "session-2",
              messages: [
                { id: "g1", role: "user", content: "hi 2" },
                { id: "g2", role: "assistant", content: "hello 2" }
              ]
            })
        };
      }

      return {
        ok: false,
        status: 404,
        text: async () =>
          JSON.stringify({
            detail: "copilot session not found"
          })
      };
    });

    render(
      <CopilotOverlay
        env={{
          VITE_COPILOT_ENABLED: "1",
          VITE_API_BASE_URL: "/api"
        }}
        mode="full"
        onClose={vi.fn()}
        open
        storage={storage}
        variant="dock"
      />
    );

    await waitFor(() => {
      expect(screen.getByText("hi 1")).toBeInTheDocument();
      expect(screen.getByText("hello 1")).toBeInTheDocument();
      expect(screen.getByText("对话 2")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "对话 2" }));

    await waitFor(() => {
      expect(screen.getByText("thread_id：session-2")).toBeInTheDocument();
      expect(screen.getByText("hi 2")).toBeInTheDocument();
      expect(screen.getByText("hello 2")).toBeInTheDocument();
    });

    expect(storage.getItem("tj-house.copilot.threadId.v1")).toBe("session-2");
  });

  it("can delete a session and resets the current thread if needed", async () => {
    const storage = createMemoryStorage();
    storage.setItem("tj-house.copilot.threadId.v1", "session-1");

    let sessions = [
      {
        thread_id: "session-2",
        title: "对话 2",
        preview: "preview 2"
      },
      {
        thread_id: "session-1",
        title: "对话 1",
        preview: "preview 1"
      }
    ];

    globalThis.fetch = vi.fn(async (url, options) => {
      if (url === "/api/copilot/sessions?limit=50&offset=0") {
        return {
          ok: true,
          status: 200,
          text: async () =>
            JSON.stringify({
              total: sessions.length,
              items: sessions
            })
        };
      }

      if (url === "/api/copilot/sessions/session-1?message_limit=500") {
        return {
          ok: true,
          status: 200,
          text: async () =>
            JSON.stringify({
              thread_id: "session-1",
              messages: [{ id: "h1", role: "assistant", content: "hello 1" }]
            })
        };
      }

      if (url === "/api/copilot/sessions/session-2?message_limit=500") {
        return {
          ok: true,
          status: 200,
          text: async () =>
            JSON.stringify({
              thread_id: "session-2",
              messages: [{ id: "g1", role: "assistant", content: "hello 2" }]
            })
        };
      }

      if (url === "/api/copilot/sessions/session-1" && options?.method === "DELETE") {
        sessions = sessions.filter((session) => session.thread_id !== "session-1");
        return {
          ok: true,
          status: 204,
          text: async () => ""
        };
      }

      return {
        ok: false,
        status: 404,
        text: async () =>
          JSON.stringify({
            detail: "copilot session not found"
          })
      };
    });

    render(
      <CopilotOverlay
        env={{
          VITE_COPILOT_ENABLED: "1",
          VITE_API_BASE_URL: "/api"
        }}
        mode="full"
        onClose={vi.fn()}
        open
        storage={storage}
        variant="dock"
      />
    );

    await waitFor(() => {
      expect(screen.getByText("hello 1")).toBeInTheDocument();
      expect(screen.getByText("对话 1")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "删除对话 对话 1" }));

    await waitFor(() => {
      expect(screen.queryByText("对话 1")).not.toBeInTheDocument();
      expect(screen.getByText("对话 2")).toBeInTheDocument();
    });

    const storedThreadId = storage.getItem("tj-house.copilot.threadId.v1");
    expect(storedThreadId).toBeTruthy();
    expect(storedThreadId).not.toBe("session-1");
  });
});
