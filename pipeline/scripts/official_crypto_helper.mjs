import { decryptResponse, encryptRequest } from "./official_crypto_lib.mjs";

async function readStdinJson() {
  const chunks = [];
  for await (const chunk of process.stdin) {
    chunks.push(chunk);
  }
  return JSON.parse(Buffer.concat(chunks).toString("utf-8"));
}

async function main() {
  const command = process.argv[2];
  const payload = await readStdinJson();

  if (command === "encrypt") {
    const encrypted = await encryptRequest(payload.payload);
    process.stdout.write(JSON.stringify(encrypted));
    return;
  }

  if (command === "decrypt") {
    const decrypted = await decryptResponse({
      headers: payload.headers ?? {},
      body: payload.body ?? {},
    });
    process.stdout.write(JSON.stringify(decrypted));
    return;
  }

  throw new Error(`unsupported command: ${command}`);
}

main().catch((error) => {
  process.stderr.write(`${error.stack ?? error}\n`);
  process.exit(1);
});
