import vm from "node:vm";

const CHUNK_URL =
  "https://szzj.zfcxjs.tj.gov.cn:9000/mhjyxxcx/js/chunk-3695a624.15c31e58.js";

let cryptoModulePromise;

export async function loadCryptoModule() {
  if (!cryptoModulePromise) {
    cryptoModulePromise = (async () => {
      const response = await fetch(CHUNK_URL);
      if (!response.ok) {
        throw new Error(`failed to fetch crypto chunk: ${response.status}`);
      }

      const code = await response.text();
      const sandbox = { window: { "webpackJsonp_plat-mini": [] } };
      vm.createContext(sandbox);
      vm.runInContext(code, sandbox);

      const pushed = sandbox.window["webpackJsonp_plat-mini"];
      if (!Array.isArray(pushed) || pushed.length === 0) {
        throw new Error("crypto chunk did not register webpack modules");
      }

      const [, modules] = pushed[0];
      const cache = {};

      function __webpack_require__(id) {
        if (cache[id]) {
          return cache[id].exports;
        }
        if (!modules[id]) {
          throw new Error(`module not found: ${id}`);
        }
        const module = { exports: {} };
        cache[id] = module;
        modules[id](module, module.exports, __webpack_require__);
        return module.exports;
      }

      __webpack_require__.d = (exports, name, getter) => {
        if (!Object.prototype.hasOwnProperty.call(exports, name)) {
          Object.defineProperty(exports, name, { enumerable: true, get: getter });
        }
      };
      __webpack_require__.r = (exports) => {
        if (typeof Symbol !== "undefined" && Symbol.toStringTag) {
          Object.defineProperty(exports, Symbol.toStringTag, { value: "Module" });
        }
        Object.defineProperty(exports, "__esModule", { value: true });
      };
      __webpack_require__.n = (mod) => {
        const getter = mod && mod.__esModule ? () => mod.default : () => mod;
        __webpack_require__.d(getter, "a", getter);
        return getter;
      };
      __webpack_require__.o = (obj, prop) => Object.prototype.hasOwnProperty.call(obj, prop);

      return __webpack_require__("9a03");
    })();
  }

  return cryptoModulePromise;
}

export function headerValue(headers, key) {
  if (!headers || typeof headers !== "object") {
    return "";
  }

  const lowerKey = key.toLowerCase();
  for (const [name, value] of Object.entries(headers)) {
    if (name.toLowerCase() === lowerKey) {
      return typeof value === "string" ? value : "";
    }
  }

  return "";
}

export async function encryptRequest(payload) {
  const crypto = await loadCryptoModule();
  return crypto.webEncrypt(payload);
}

export async function decryptResponse({ headers, body }) {
  const crypto = await loadCryptoModule();
  const appKey = headerValue(headers, "app-key");
  const digest = headerValue(headers, "md5");
  const cipher = body?.result;

  if (!appKey || typeof cipher !== "string") {
    throw new Error("response is missing app-key or result");
  }

  const sm4Key = crypto.sm2Decrypt(appKey, true);
  const plain = crypto.sm4Decrypt(cipher, sm4Key);
  const computedDigest = crypto.sm3Encrypt(plain);
  if (digest && computedDigest !== digest) {
    throw new Error("digest validation failed");
  }

  return JSON.parse(plain);
}
