export function asError(error) {
  return error instanceof Error ? error : new Error(String(error));
}

