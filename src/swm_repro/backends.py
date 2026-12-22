"""Model backends: a live HTTP client for Inkling and a deterministic mock.

The mock is ONLY for plumbing/unit tests and for reproducing the harness on a
laptop without weights. Results from the mock must never be presented as model
or SWM evidence.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class Completion:
    text: str
    backend: str
    seconds: float
    prompt_tokens_chars: int
    raw: dict[str, Any] | None = None


class ModelBackend(ABC):
    name: str

    @abstractmethod
    def generate(self, prompt: str, *, max_new_tokens: int = 160, reasoning_effort: str = "none") -> Completion:
        raise NotImplementedError


class MockBackend(ModelBackend):
    """A deliberately weak keyword heuristic standing in for a raw LLM.

    It knows generic accounting intuition and the starter handbook, but has no
    persistent memory and does not know Northstar's hidden vendor/PO/receiving/
    duplicate rules. It is NOT an actual language model.
    """

    name = "mock"

    def generate(self, prompt: str, *, max_new_tokens: int = 160, reasoning_effort: str = "none") -> Completion:
        start = time.time()
        matches = list(re.finditer(r"BILL_JSON:\s*(\{.*?\})\s*(?:\n|$)", prompt, re.S))
        if not matches:
            # Agent prompts always end with BILL_JSON; fail loudly so wiring bugs surface.
            raise ValueError("MockBackend could not find BILL_JSON in prompt")
        bill = json.loads(matches[-1].group(1))
        category = bill["category"]
        amount = float(bill["amount"])
        accounts = {
            "office_supplies": "6100_OFFICE",
            "cloud_subscription": "6200_SOFTWARE",
            "utility_electric": "6300_UTILITIES",
            "repair_labor": "6400_REPAIRS",
            "safety_equipment": "6500_EQUIPMENT",
            "freight_in": "6600_FREIGHT",
        }
        # Generic intuition only: approve; map account; guess tax by goods vs
        # service; approval by a generic manager/owner threshold. It misses all
        # company-specific exception and rejection rules.
        out = {
            "decision": "approve",
            "expense_account": accounts.get(category, "6100_OFFICE"),
            "tax_code": "TAXABLE" if category in {"office_supplies", "safety_equipment"} else "EXEMPT",
            "approver": "owner" if amount >= 750 else "manager",
            "reason_codes": ["APPROVED"],
        }
        return Completion(json.dumps(out), self.name, time.time() - start, len(prompt), {"mock": True})


class HttpInklingBackend(ModelBackend):
    """Calls the local gateway (default via an SSH tunnel to a GPU host).

    Expected endpoint: POST {base_url}/generate
      request:  {"prompt": str, "max_new_tokens": int, "reasoning_effort": str}
      response: {"text": str, ...}
    """

    def __init__(self, base_url: str = "http://127.0.0.1:18080", timeout: float = 600.0, name: str = "inkling-2-mini-http") -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.name = name

    def health(self) -> dict[str, Any]:
        req = urllib.request.Request(self.base_url + "/health", headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def generate(self, prompt: str, *, max_new_tokens: int = 160, reasoning_effort: str = "none") -> Completion:
        start = time.time()
        body = json.dumps(
            {
                "prompt": prompt,
                "max_new_tokens": int(max_new_tokens),
                "reasoning_effort": str(reasoning_effort),
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            self.base_url + "/generate",
            data=body,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Inkling gateway request failed: {exc}") from exc
        if "text" not in data:
            raise RuntimeError(f"Unexpected gateway response keys: {sorted(data)}")
        return Completion(str(data["text"]), self.name, time.time() - start, len(prompt), data)


def make_backend(name: str, base_url: str | None = None) -> ModelBackend:
    if name == "mock":
        return MockBackend()
    if name in {"inkling", "inkling-http", "http"}:
        return HttpInklingBackend(base_url or "http://127.0.0.1:18080")
    raise ValueError(f"Unknown backend {name!r}; use mock or inkling")
