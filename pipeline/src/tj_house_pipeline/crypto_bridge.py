from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Dict


class OfficialCryptoBridge:
    def __init__(self) -> None:
        self._script_path = Path(__file__).resolve().parents[2] / "scripts" / "official_crypto_helper.mjs"

    def encrypt_request(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._invoke("encrypt", {"payload": payload})

    def decrypt_response(
        self,
        *,
        response_headers: Dict[str, str],
        response_body: Dict[str, Any],
    ) -> Dict[str, Any]:
        return self._invoke(
            "decrypt",
            {
                "headers": response_headers,
                "body": response_body,
            },
        )

    def _invoke(self, command: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        completed = subprocess.run(
            ["node", str(self._script_path), command],
            input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(completed.stderr.decode("utf-8"))
        return json.loads(completed.stdout.decode("utf-8"))
