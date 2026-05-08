import { mkdir, writeFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import path from "node:path";
import process from "node:process";

import { chromium } from "playwright";

import { decryptResponse } from "./official_crypto_lib.mjs";

function toBoolean(value) {
  if (typeof value === "boolean") {
    return value;
  }
  if (typeof value === "number") {
    return value !== 0;
  }
  if (typeof value !== "string") {
    return false;
  }
  const normalized = value.trim().toLowerCase();
  return ["1", "true", "yes", "y", "on"].includes(normalized);
}

async function safeScreenshot(page, outputDir, label) {
  try {
    const fileName = `screen_${label}.png`;
    await page.screenshot({
      path: path.join(outputDir, fileName),
      fullPage: true,
    });
    return fileName;
  } catch {
    return null;
  }
}

function parseArgs(argv) {
  const args = { config: "" };
  for (let index = 0; index < argv.length; index += 1) {
    const current = argv[index];
    if (current === "--config") {
      args.config = argv[index + 1] ?? "";
      index += 1;
    }
  }
  if (!args.config) {
    throw new Error("missing --config <path>");
  }
  return args;
}

function timestampId() {
  return new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z");
}

function slugify(value) {
  return String(value).replace(/[^0-9A-Za-z_.-]+/g, "_").replace(/^_+|_+$/g, "") || "capture";
}

function buildPageUrl(template, targets) {
  return template
    .replaceAll("{bjh}", encodeURIComponent(String(targets.bjh ?? "")))
    .replaceAll("{zzlx}", encodeURIComponent(String(targets.zzlx ?? "")))
    .replaceAll("{licno}", encodeURIComponent(String(targets.licno ?? "")));
}

function isTrackedEndpoint(url, endpoint) {
  return url.includes(endpoint);
}

function sameOrigin(url, origin) {
  try {
    return new URL(url).origin === origin;
  } catch {
    return false;
  }
}

function shouldTraceNetworkResponse(response, pageOrigin) {
  const request = response.request();
  const resourceType = request.resourceType();
  if (!["xhr", "fetch"].includes(resourceType)) {
    return false;
  }
  return sameOrigin(response.url(), pageOrigin);
}

function runtimeInitScript() {
  const MAX_TRACE = 5000;
  const MAX_STRING_LENGTH = 4000;
  let nextSeq = 0;
  const trace = [];

  const truncateString = (value) => {
    if (typeof value !== "string") {
      return value;
    }
    if (value.length <= MAX_STRING_LENGTH) {
      return value;
    }
    return `${value.slice(0, MAX_STRING_LENGTH)}...[truncated ${value.length - MAX_STRING_LENGTH} chars]`;
  };

  const safeClone = (value, depth = 0) => {
    if (depth > 4) {
      return "[depth-limit]";
    }
    if (value == null || typeof value === "number" || typeof value === "boolean") {
      return value;
    }
    if (typeof value === "string") {
      return truncateString(value);
    }
    if (typeof value === "bigint") {
      return String(value);
    }
    if (typeof value === "function") {
      return `[function ${value.name || "anonymous"}]`;
    }
    if (value instanceof Error) {
      return {
        name: value.name,
        message: value.message,
        stack: truncateString(String(value.stack ?? "")),
      };
    }
    if (typeof Headers !== "undefined" && value instanceof Headers) {
      const result = {};
      for (const [key, entryValue] of value.entries()) {
        result[key] = safeClone(entryValue, depth + 1);
      }
      return result;
    }
    if (typeof URLSearchParams !== "undefined" && value instanceof URLSearchParams) {
      return value.toString();
    }
    if (typeof FormData !== "undefined" && value instanceof FormData) {
      return Array.from(value.entries()).map(([key, entryValue]) => [
        key,
        typeof entryValue === "string"
          ? truncateString(entryValue)
          : `[${entryValue?.constructor?.name || "binary"}]`,
      ]);
    }
    if (value instanceof ArrayBuffer) {
      return `[ArrayBuffer ${value.byteLength}]`;
    }
    if (ArrayBuffer.isView(value)) {
      return `[${value.constructor?.name || "TypedArray"} ${value.byteLength ?? value.length ?? 0}]`;
    }
    if (Array.isArray(value)) {
      return value.slice(0, 20).map((item) => safeClone(item, depth + 1));
    }
    if (typeof value === "object") {
      const result = {};
      const keys = Object.keys(value);
      for (const key of keys.slice(0, 30)) {
        result[key] = safeClone(value[key], depth + 1);
      }
      if (keys.length > 30) {
        result.__truncated_keys__ = keys.length - 30;
      }
      return result;
    }
    return truncateString(String(value));
  };

  const sameOriginInPage = (url) => {
    try {
      return new URL(url, window.location.href).origin === window.location.origin;
    } catch {
      return false;
    }
  };

  const pushTrace = (type, payload = {}) => {
    nextSeq += 1;
    trace.push({
      seq: nextSeq,
      at: new Date().toISOString(),
      type,
      payload: safeClone(payload),
    });
    if (trace.length > MAX_TRACE) {
      trace.shift();
    }
  };

  Object.defineProperty(window, "__officialCaptureTrace", {
    value: trace,
    configurable: false,
    enumerable: false,
    writable: false,
  });
  Object.defineProperty(window, "__officialCaptureSafeClone", {
    value: safeClone,
    configurable: false,
    enumerable: false,
    writable: false,
  });
  Object.defineProperty(window, "__pushOfficialCaptureTrace", {
    value: pushTrace,
    configurable: false,
    enumerable: false,
    writable: false,
  });

  const patchCookieWrites = () => {
    const patchProto = (proto) => {
      if (!proto) {
        return;
      }
      const descriptor = Object.getOwnPropertyDescriptor(proto, "cookie");
      if (!descriptor || typeof descriptor.set !== "function" || descriptor.set.__officialWrapped) {
        return;
      }

      const wrappedSetter = function wrappedCookieSetter(value) {
        pushTrace("cookie_set", { value });
        return descriptor.set.call(this, value);
      };
      wrappedSetter.__officialWrapped = true;

      Object.defineProperty(proto, "cookie", {
        configurable: true,
        enumerable: descriptor.enumerable,
        get() {
          return descriptor.get.call(this);
        },
        set: wrappedSetter,
      });
    };

    try {
      patchProto(Document.prototype);
      if (typeof HTMLDocument !== "undefined") {
        patchProto(HTMLDocument.prototype);
      }
    } catch (error) {
      pushTrace("hook_error", { hook: "cookie", error });
    }
  };

  const patchStorage = () => {
    try {
      const proto = Object.getPrototypeOf(window.localStorage);
      if (!proto || proto.__officialWrapped) {
        return;
      }

      const identifyStorage = (target) => {
        if (target === window.localStorage) {
          return "localStorage";
        }
        if (target === window.sessionStorage) {
          return "sessionStorage";
        }
        return "storage";
      };

      const originalGetItem = proto.getItem;
      const originalSetItem = proto.setItem;
      const originalRemoveItem = proto.removeItem;
      const originalClear = proto.clear;

      proto.getItem = function wrappedGetItem(key) {
        const value = originalGetItem.call(this, key);
        if (key === "slider" || key === "point") {
          pushTrace("storage_get", {
            storage: identifyStorage(this),
            key,
            value,
          });
        }
        return value;
      };

      proto.setItem = function wrappedSetItem(key, value) {
        pushTrace("storage_set", {
          storage: identifyStorage(this),
          key,
          value,
        });
        return originalSetItem.call(this, key, value);
      };

      proto.removeItem = function wrappedRemoveItem(key) {
        pushTrace("storage_remove", {
          storage: identifyStorage(this),
          key,
        });
        return originalRemoveItem.call(this, key);
      };

      proto.clear = function wrappedClear() {
        pushTrace("storage_clear", {
          storage: identifyStorage(this),
        });
        return originalClear.call(this);
      };

      proto.__officialWrapped = true;
    } catch (error) {
      pushTrace("hook_error", { hook: "storage", error });
    }
  };

  const patchCaptchaVerificationAssignment = () => {
    // Disabled: mutating Object.prototype can subtly change app behavior (e.g. `'key' in obj`).
  };

  const patchFetch = () => {
    try {
      if (typeof window.fetch !== "function" || window.fetch.__officialWrapped) {
        return;
      }

      const originalFetch = window.fetch.bind(window);
      const wrappedFetch = async function wrappedFetch(input, init) {
        const requestUrl = typeof input === "string" ? input : input?.url ?? "";
        const requestMethod = init?.method ?? input?.method ?? "GET";
        const requestHeaders = init?.headers ?? input?.headers ?? {};
        const requestBody = init?.body ?? null;
        const shouldCaptureStack = /captcha/i.test(String(requestUrl));

        if (sameOriginInPage(requestUrl)) {
          pushTrace("fetch_call", {
            url: requestUrl,
            method: requestMethod,
            headers: requestHeaders,
            body: requestBody,
            stack: shouldCaptureStack ? new Error("fetch_call").stack : undefined,
          });
        }

        const response = await originalFetch(input, init);

        if (sameOriginInPage(response.url || requestUrl)) {
          pushTrace("fetch_response", {
            url: response.url || requestUrl,
            status: response.status,
          });
        }

        return response;
      };

      wrappedFetch.__officialWrapped = true;
      window.fetch = wrappedFetch;
    } catch (error) {
      pushTrace("hook_error", { hook: "fetch", error });
    }
  };

  const patchXhr = () => {
    try {
      const proto = XMLHttpRequest.prototype;
      if (!proto || proto.__officialWrapped) {
        return;
      }

      const originalOpen = proto.open;
      const originalSetRequestHeader = proto.setRequestHeader;
      const originalSend = proto.send;

      proto.open = function wrappedOpen(method, url, ...rest) {
        this.__officialTraceMeta = {
          method,
          url: String(url),
          headers: {},
        };
        const requestUrl = String(url);
        if (sameOriginInPage(requestUrl) && /captcha/i.test(requestUrl)) {
          pushTrace("xhr_open", {
            url: requestUrl,
            method,
            stack: new Error("xhr_open").stack,
          });
        }
        return originalOpen.call(this, method, url, ...rest);
      };

      proto.setRequestHeader = function wrappedSetRequestHeader(name, value) {
        if (this.__officialTraceMeta) {
          this.__officialTraceMeta.headers[name] = value;
        }
        return originalSetRequestHeader.call(this, name, value);
      };

      proto.send = function wrappedSend(body) {
        const meta = this.__officialTraceMeta || {};
        const requestUrl = meta.url ?? this.responseURL ?? "";
        const shouldCaptureStack = /captcha/i.test(String(requestUrl));

        if (sameOriginInPage(requestUrl)) {
          pushTrace("xhr_send", {
            url: requestUrl,
            method: meta.method ?? "GET",
            headers: meta.headers ?? {},
            body,
            stack: shouldCaptureStack ? new Error("xhr_send").stack : undefined,
          });
          this.addEventListener("loadend", () => {
            pushTrace("xhr_loadend", {
              url: this.responseURL || requestUrl,
              status: this.status,
              response_type: this.responseType || "text",
            });
          }, { once: true });
        }

        return originalSend.call(this, body);
      };

      proto.__officialWrapped = true;
    } catch (error) {
      pushTrace("hook_error", { hook: "xhr", error });
    }
  };

  const installVueEmitHook = () => {
    const findVuePrototype = () => {
      const appRoot = document.getElementById("app");
      const direct = appRoot?.__vue__;
      if (direct?.constructor?.prototype?.$emit) {
        return direct.constructor.prototype;
      }

      const nodes = document.querySelectorAll("*");
      for (const node of nodes) {
        const instance = node?.__vue__;
        if (instance?.constructor?.prototype?.$emit) {
          return instance.constructor.prototype;
        }
      }

      return null;
    };

    const hook = () => {
      const proto = findVuePrototype();
      if (!proto || typeof proto.$emit !== "function") {
        return false;
      }
      if (proto.$emit.__officialWrapped) {
        return true;
      }

      const originalEmit = proto.$emit;
      const interestingEvents = new Set(["success", "error", "closeBox"]);

      function wrappedEmit(event, ...args) {
        const shouldLog =
          interestingEvents.has(event) ||
          args.some(
            (arg) =>
              arg &&
              typeof arg === "object" &&
              Object.prototype.hasOwnProperty.call(arg, "captchaVerification"),
          );

        if (shouldLog) {
          pushTrace("vue_emit", {
            event,
            component_name: this?.$options?.name || this?.$options?._componentTag || null,
            parent_name: this?.$parent?.$options?.name || this?.$parent?.$options?._componentTag || null,
            args,
          });
        }

        return originalEmit.call(this, event, ...args);
      }

      wrappedEmit.__officialWrapped = true;
      proto.$emit = wrappedEmit;
      pushTrace("vue_emit_hook_installed", {});
      return true;
    };

    let attempts = 0;
    const timer = window.setInterval(() => {
      attempts += 1;
      try {
        if (hook()) {
          window.clearInterval(timer);
          return;
        }
        if (attempts >= 240) {
          pushTrace("vue_emit_hook_timeout", { attempts });
          window.clearInterval(timer);
        }
      } catch (error) {
        pushTrace("hook_error", { hook: "vue_emit", error });
        window.clearInterval(timer);
      }
    }, 250);
  };

  const installWebpackRequireHook = () => {
    // Disabled by default: injecting into webpack chunk arrays is unnecessary for our capture flow.
  };

  const installWebEncryptTrace = () => {
    // Disabled by default: crypto tracing isn't required for the data capture artifacts we want.
  };

  window.addEventListener("error", (event) => {
    pushTrace("window_error", {
      message: event.message,
      filename: event.filename,
      lineno: event.lineno,
      colno: event.colno,
    });
  });

  window.addEventListener("unhandledrejection", (event) => {
    pushTrace("unhandledrejection", {
      reason: event.reason,
    });
  });

  document.addEventListener("DOMContentLoaded", () => {
    pushTrace("domcontentloaded", { href: window.location.href });
  });

  pushTrace("init", {
    href: window.location.href,
    user_agent: navigator.userAgent,
  });

  patchCookieWrites();
  patchStorage();
  patchCaptchaVerificationAssignment();
  patchFetch();
  patchXhr();
  installWebpackRequireHook();
  installWebEncryptTrace();
  installVueEmitHook();
}

async function writeJson(filePath, payload) {
  await writeFile(filePath, `${JSON.stringify(payload, null, 2)}\n`, "utf-8");
}

function readRequestPostData(request) {
  try {
    return request.postDataJSON?.() ?? request.postData();
  } catch {
    return request.postData();
  }
}

function normalizeDisplayEnv() {
  const wslgX11Socket = "/mnt/wslg/.X11-unix/X0";
  const currentDisplay = process.env.DISPLAY ?? "";
  if (!existsSync(wslgX11Socket)) {
    return null;
  }
  if (!currentDisplay || currentDisplay === "127.0.0.1:0.0") {
    process.env.DISPLAY = ":0";
    return process.env.DISPLAY;
  }
  return currentDisplay;
}

function isSuccessfulPayload(payload) {
  if (!payload || typeof payload !== "object") {
    return false;
  }
  if (payload.code === 5365591 || payload.code === -1) {
    return false;
  }
  if (!("data" in payload)) {
    return false;
  }
  if (payload.data == null) {
    return false;
  }
  if (Array.isArray(payload.data)) {
    return payload.data.length > 0;
  }
  if (typeof payload.data === "object") {
    return Object.keys(payload.data).length > 0;
  }
  return true;
}

async function tryAutoPickBuilding(page) {
  const result = { ok: false, attempted: false, error: null };
  try {
    const input = page.locator('input[placeholder="下拉菜单"]');
    const count = await input.count();
    if (count === 0) {
      return result;
    }
    result.attempted = true;

    await input.first().scrollIntoViewIfNeeded();
    await input.first().click({ timeout: 5000 });

    const option = page.locator(".el-select-dropdown__item:not(.is-disabled)");
    await option.first().click({ timeout: 5000 });

    result.ok = true;
    return result;
  } catch (error) {
    result.attempted = true;
    result.error = String(error);
    return result;
  }
}

async function readPageStorage(page) {
  return page.evaluate(() => {
    const serializeStorage = (storage) => {
      const data = {};
      for (let index = 0; index < storage.length; index += 1) {
        const key = storage.key(index);
        data[key] = storage.getItem(key);
      }
      return data;
    };

    return {
      page_url: window.location.href,
      title: document.title,
      document_cookie: document.cookie,
      local_storage: serializeStorage(window.localStorage),
      session_storage: serializeStorage(window.sessionStorage),
    };
  });
}

async function readRuntimeTrace(page) {
  return page.evaluate(() => {
    return Array.isArray(window.__officialCaptureTrace) ? window.__officialCaptureTrace : [];
  });
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const configPath = path.resolve(args.config);
  const config = JSON.parse(await import("node:fs/promises").then((fs) => fs.readFile(configPath, "utf-8")));
  const outputRoot = path.resolve(path.dirname(configPath), config.output_root ?? "../artifacts/manual_official_capture");
  const runId = timestampId();
  const outputDir = path.join(outputRoot, runId);
  const pageUrl = buildPageUrl(config.page_url_template, config.targets ?? {});
  const detailEndpoint = config.detail_endpoint ?? "/api/spfxsxkqyd/xsxkLogin/publicGETXkzAndZjjg";
  const lpxxEndpoint = config.lpxx_endpoint ?? "/api/spfxsxkqyd/xsxkLogin/newGETLpxx";
  const overallTimeoutMs = Number(config.overall_timeout_ms ?? 300000);
  const postDetailWaitMs = Number(config.post_detail_wait_ms ?? 60000);
  const enableRuntimeHooks = toBoolean(config.enable_runtime_hooks ?? config.debug_runtime_hooks ?? false);
  const ensureDetailProbeMs = Number(config.ensure_detail_probe_ms ?? 12000);
  const ensureDetailMaxAttempts = Math.max(1, Number(config.ensure_detail_max_attempts ?? 2));
  const ensureDetailDelayMs = Math.max(0, Number(config.ensure_detail_delay_ms ?? 1000));
  const exitOnGate = toBoolean(config.exit_on_gate ?? false);
  const exitOnGateDelayMs = Math.max(0, Number(config.exit_on_gate_delay_ms ?? 750));
  const appliedDisplay = normalizeDisplayEnv();
  const pageOrigin = new URL(pageUrl).origin;

  await mkdir(outputDir, { recursive: true });

  const summary = {
    run_id: runId,
    config_path: configPath,
    page_url: pageUrl,
    output_dir: outputDir,
    detail_endpoint: detailEndpoint,
    lpxx_endpoint: lpxxEndpoint,
    captures: [],
    detail_success: false,
    lpxx_success: false,
    verification_gate_seen: false,
    applied_display: appliedDisplay,
    enable_runtime_hooks: enableRuntimeHooks,
    ensure_detail_probe_ms: ensureDetailProbeMs,
    ensure_detail_max_attempts: ensureDetailMaxAttempts,
    exit_on_gate: exitOnGate,
    detail_codes: [],
    lpxx_codes: [],
    detail_request_seen: false,
    lpxx_request_seen: false,
    traced_network_count: 0,
    traced_network_urls: [],
    session_snapshots: [],
    runtime_trace_files: [],
    request_failures: [],
    request_events: [],
    console_messages: [],
    page_errors: [],
    started_at: new Date().toISOString(),
  };

  console.log(`Opening visible browser: ${pageUrl}`);
  console.log("Complete the official slider captcha in the browser window.");
  console.log("If the page shows a building selector, choose one building to trigger the lpxx request.");
  if (appliedDisplay) {
    console.log(`Using DISPLAY=${appliedDisplay}`);
  }

  const browser = await chromium.launch({
    headless: false,
    args: ["--disable-dev-shm-usage"],
  });
  const context = await browser.newContext({ viewport: { width: 1440, height: 960 } });
  const page = await context.newPage();
  let snapshotIndex = 0;
  let runtimeTraceIndex = 0;
  let runtimeTraceSeq = 0;
  let doneSettled = false;

  let resolveDone;
  let rejectDone;
  const done = new Promise((resolve, reject) => {
    resolveDone = resolve;
    rejectDone = reject;
  });

  const resolveDoneOnce = () => {
    if (doneSettled) {
      return;
    }
    doneSettled = true;
    resolveDone();
  };

  const rejectDoneOnce = (error) => {
    if (doneSettled) {
      return;
    }
    doneSettled = true;
    rejectDone(error);
  };

  let detailCapturedAt = 0;
  let detailWaitTimer;

  const armPostDetailTimer = () => {
    if (detailWaitTimer) {
      clearTimeout(detailWaitTimer);
    }
    detailWaitTimer = setTimeout(() => resolveDone(), postDetailWaitMs);
  };

  const overallTimer = setTimeout(() => {
    rejectDoneOnce(new Error(`capture timed out after ${overallTimeoutMs}ms`));
  }, overallTimeoutMs);

  const saveRuntimeTraceDelta = async (tag) => {
    let traceEntries = [];
    try {
      traceEntries = await readRuntimeTrace(page);
    } catch (error) {
      return {
        file: null,
        count: 0,
        error: String(error),
      };
    }

    const newEntries = traceEntries.filter((entry) => Number(entry?.seq ?? 0) > runtimeTraceSeq);
    if (newEntries.length === 0) {
      return {
        file: null,
        count: 0,
        error: null,
      };
    }

    runtimeTraceSeq = Math.max(runtimeTraceSeq, ...newEntries.map((entry) => Number(entry?.seq ?? 0)));
    runtimeTraceIndex += 1;
    const fileName = `runtime_trace_${String(runtimeTraceIndex).padStart(2, "0")}_${slugify(tag)}.json`;
    const payload = {
      captured_at: new Date().toISOString(),
      tag,
      entries: newEntries,
    };
    await writeJson(path.join(outputDir, fileName), payload);
    summary.runtime_trace_files.push({
      file: fileName,
      tag,
      count: newEntries.length,
      captured_at: payload.captured_at,
    });
    return {
      file: fileName,
      count: newEntries.length,
      error: null,
    };
  };

  const saveSessionSnapshot = async (tag, extra = {}) => {
    snapshotIndex += 1;
    let pageState = null;
    let pageStateError = null;
    try {
      pageState = await readPageStorage(page);
    } catch (error) {
      pageStateError = String(error);
    }

    let cookies = [];
    let cookiesError = null;
    try {
      cookies = await context.cookies();
    } catch (error) {
      cookiesError = String(error);
    }

    const runtimeTrace = await saveRuntimeTraceDelta(tag);

    const snapshot = {
      captured_at: new Date().toISOString(),
      tag,
      page_state: pageState,
      page_state_error: pageStateError,
      cookies,
      cookies_error: cookiesError,
      runtime_trace_file: runtimeTrace.file,
      runtime_trace_count: runtimeTrace.count,
      runtime_trace_error: runtimeTrace.error,
      extra,
    };
    const fileName = `session_${String(snapshotIndex).padStart(2, "0")}_${slugify(tag)}.json`;
    await writeJson(path.join(outputDir, fileName), snapshot);
    summary.session_snapshots.push({
      file: fileName,
      tag,
      captured_at: snapshot.captured_at,
      extra,
    });
  };

  page.on("requestfailed", async (request) => {
    if (!sameOrigin(request.url(), pageOrigin)) {
      return;
    }
    summary.request_failures.push({
      at: new Date().toISOString(),
      url: request.url(),
      method: request.method(),
      resource_type: request.resourceType(),
      failure: request.failure()?.errorText ?? "unknown",
    });
  });

  page.on("request", (request) => {
    if (!sameOrigin(request.url(), pageOrigin)) {
      return;
    }
    const url = request.url();
    const resourceType = request.resourceType();
    if (!["xhr", "fetch"].includes(resourceType)) {
      return;
    }
    const isDetail = isTrackedEndpoint(url, detailEndpoint);
    const isLpxx = isTrackedEndpoint(url, lpxxEndpoint);
    const isCaptcha = /\/captcha\//.test(url);
    if (!(isDetail || isLpxx || isCaptcha)) {
      return;
    }
    if (isDetail) {
      summary.detail_request_seen = true;
    }
    if (isLpxx) {
      summary.lpxx_request_seen = true;
    }
    if (summary.request_events.length < 200) {
      summary.request_events.push({
        at: new Date().toISOString(),
        url,
        method: request.method(),
        resource_type: resourceType,
      });
    }
  });

  page.on("console", async (message) => {
    let args = [];
    try {
      args = await Promise.all(message.args().map(async (handle) => {
        try {
          return await handle.jsonValue();
        } catch {
          return await handle.evaluate((value) => String(value));
        }
      }));
    } catch (error) {
      args = [`<console-args-error: ${String(error)}>`];
    }

    summary.console_messages.push({
      at: new Date().toISOString(),
      type: message.type(),
      text: message.text(),
      args,
    });
  });

  page.on("pageerror", (error) => {
    summary.page_errors.push({
      at: new Date().toISOString(),
      message: error.message,
      stack: error.stack ?? null,
    });
  });

  page.on("response", async (response) => {
    const url = response.url();
    const request = response.request();
    const resourceType = request.resourceType();
    const trackedKind = isTrackedEndpoint(url, detailEndpoint)
      ? "detail"
      : isTrackedEndpoint(url, lpxxEndpoint)
        ? "lpxx"
        : "network";
    if (trackedKind === "network" && !shouldTraceNetworkResponse(response, pageOrigin)) {
      return;
    }

    const responseHeaders = await response.allHeaders();
    const rawText = await response.text();
    let responseBody;
    try {
      responseBody = JSON.parse(rawText);
    } catch {
      responseBody = { raw_text: rawText };
    }

    let decrypted = null;
    let decryptError = null;
    if (responseBody && typeof responseBody === "object" && "result" in responseBody) {
      try {
        decrypted = await decryptResponse({ headers: responseHeaders, body: responseBody });
      } catch (error) {
        decryptError = String(error);
      }
    }

    const capture = {
      captured_at: new Date().toISOString(),
      kind: trackedKind,
      url,
      request: {
        method: request.method(),
        url: request.url(),
        resource_type: resourceType,
        headers: await request.allHeaders(),
        post_data: readRequestPostData(request),
      },
      response: {
        status: response.status(),
        headers: responseHeaders,
        body: responseBody,
      },
      decrypted,
      decrypt_error: decryptError,
    };
    summary.captures.push(capture);
    if (capture.kind === "detail") {
      summary.detail_codes.push(decrypted?.code ?? null);
    } else if (capture.kind === "lpxx") {
      summary.lpxx_codes.push(decrypted?.code ?? null);
    } else {
      summary.traced_network_count += 1;
      if (!summary.traced_network_urls.includes(url)) {
        summary.traced_network_urls.push(url);
      }
    }

    const captureName = `${capture.kind}_${String(summary.captures.length).padStart(2, "0")}_${slugify(config.targets?.licno ?? config.targets?.bjh ?? "capture")}.json`;
    await writeJson(path.join(outputDir, captureName), capture);

    const needsSessionSnapshot =
      capture.kind !== "network" ||
      /captcha|verify|block/i.test(url) ||
      decrypted?.code === 5365591 ||
      decrypted?.code === -1;
    if (needsSessionSnapshot) {
      await saveSessionSnapshot(`after_${capture.kind}_${summary.captures.length}`, {
        url,
        method: request.method(),
        resource_type: resourceType,
        decrypted_code: decrypted?.code ?? null,
      });
      const screenshotName = await safeScreenshot(
        page,
        outputDir,
        `${String(summary.captures.length).padStart(2, "0")}_${capture.kind}`,
      );
      if (screenshotName) {
        summary.session_snapshots[summary.session_snapshots.length - 1].screenshot = screenshotName;
      }
    }

    if (decrypted?.code === 5365591) {
      summary.verification_gate_seen = true;
      console.log(`[gate] ${capture.kind} returned code 5365591, waiting for manual verification.`);
      if (exitOnGate) {
        console.log(`[exit] exit_on_gate enabled, finishing in ${exitOnGateDelayMs}ms.`);
        setTimeout(() => resolveDoneOnce(), exitOnGateDelayMs);
      }
      return;
    }

    if (capture.kind === "detail" && isSuccessfulPayload(decrypted)) {
      summary.detail_success = true;
      detailCapturedAt = Date.now();
      console.log("[ok] captured decrypted detail response. Waiting briefly for optional lpxx responses.");
      const autoPick = await tryAutoPickBuilding(page);
      if (autoPick.attempted) {
        summary.auto_picked_building = autoPick;
        if (autoPick.ok) {
          console.log("[auto] selected first building option to trigger lpxx request.");
        } else {
          console.log(`[auto] failed to auto-pick building: ${autoPick.error ?? "unknown error"}`);
        }
      }
      armPostDetailTimer();
      return;
    }

    if (capture.kind === "lpxx" && isSuccessfulPayload(decrypted)) {
      summary.lpxx_success = true;
      console.log("[ok] captured decrypted lpxx response.");
      if (detailCapturedAt > 0) {
        armPostDetailTimer();
      }
      return;
    }

    if (decrypted?.code === -1) {
      console.log(`[warn] ${capture.kind} returned code -1: ${decrypted?.message ?? "unknown error"}`);
      return;
    }

    if (capture.kind === "network") {
      console.log(`[net] ${request.method()} ${url}`);
    }
  });

  const ensureDetailRequestStarts = async () => {
    for (let attempt = 1; attempt <= ensureDetailMaxAttempts; attempt += 1) {
      if (summary.detail_request_seen || summary.detail_codes.length > 0) {
        return {
          ok: true,
          reason: summary.detail_codes.length > 0 ? "detail_response_seen" : "detail_request_seen",
          attempts: attempt,
        };
      }

      try {
        await page.waitForRequest((req) => req.url().includes(detailEndpoint), { timeout: ensureDetailProbeMs });
        summary.detail_request_seen = true;
        return {
          ok: true,
          reason: "detail_request_wait_satisfied",
          attempts: attempt,
        };
      } catch {
        // fall through
      }

      if (attempt >= ensureDetailMaxAttempts) {
        break;
      }

      console.log(
        `[recover] no detail request seen within ${ensureDetailProbeMs}ms; reloading canonical URL (${attempt}/${ensureDetailMaxAttempts - 1}).`,
      );
      await saveSessionSnapshot(`before_recover_${attempt}`, {
        reason: "no_detail_request_seen",
        attempt,
      });
      await safeScreenshot(page, outputDir, `recover_${String(attempt).padStart(2, "0")}_before`);

      if (ensureDetailDelayMs) {
        await page.waitForTimeout(ensureDetailDelayMs);
      }
      await page.goto(pageUrl, { waitUntil: "domcontentloaded" });
      await saveSessionSnapshot(`after_recover_${attempt}`, {
        page_url: pageUrl,
        attempt,
      });
      await safeScreenshot(page, outputDir, `recover_${String(attempt).padStart(2, "0")}_after`);
    }

    return { ok: false, reason: "timeout" };
  };

  try {
    if (enableRuntimeHooks) {
      await page.addInitScript(runtimeInitScript);
    }
    await page.goto(pageUrl, { waitUntil: "domcontentloaded" });
    await saveSessionSnapshot("after_domcontentloaded", { page_url: pageUrl });
    const initialScreenshot = await safeScreenshot(page, outputDir, "00_after_domcontentloaded");
    if (initialScreenshot) {
      summary.session_snapshots[summary.session_snapshots.length - 1].screenshot = initialScreenshot;
    }
    summary.ensure_detail_result = await ensureDetailRequestStarts();
    await done;
  } finally {
    clearTimeout(overallTimer);
    if (detailWaitTimer) {
      clearTimeout(detailWaitTimer);
    }
    summary.completed_at = new Date().toISOString();
    await saveSessionSnapshot("before_close", {
      detail_success: summary.detail_success,
      lpxx_success: summary.lpxx_success,
      verification_gate_seen: summary.verification_gate_seen,
    });
    const finalScreenshot = await safeScreenshot(page, outputDir, "99_before_close");
    if (finalScreenshot) {
      summary.session_snapshots[summary.session_snapshots.length - 1].screenshot = finalScreenshot;
    }
    await writeJson(path.join(outputDir, "capture_summary.json"), summary);
    await context.close();
    await browser.close();
  }

  console.log(JSON.stringify({
    run_id: summary.run_id,
    output_dir: summary.output_dir,
    detail_success: summary.detail_success,
    lpxx_success: summary.lpxx_success,
    verification_gate_seen: summary.verification_gate_seen,
    captures: summary.captures.length,
  }, null, 2));
}

main().catch(async (error) => {
  console.error(error.stack ?? String(error));
  process.exit(1);
});
