"""Swappable LLM client: lets every dimension and the Gateway call a model
without caring whether it is a real API or a deterministic mock.

MockLLMClient lets the whole pipeline be built, run, and unit-tested with
zero API cost and deterministic output. Setting ARISTOTLE_LLM_MODE=anthropic
swaps in AnthropicLLMClient with no other code change, because every caller
depends only on the LLMClient interface below. Each client also records
how many calls and tokens it used, so a run can report its cost.
"""
from __future__ import annotations

import os
from abc import ABC, abstractmethod


# Published list prices in US dollars per million tokens (input, output), as
# read from the provider's model overview page on 2026-11-11. Prices change;
# treat any cost computed from this table as an estimate and check the
# billing page for the real figure. The Haiku figure is the page's "from"
# price.
PRICES_PER_MTOK = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-fable-5-2": (8.00, 40.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int):
    """Estimated cost of a run, or None when the model's price is unknown."""
    if model == "mock":
        return 0.0
    if model not in PRICES_PER_MTOK:
        return None
    price_in, price_out = PRICES_PER_MTOK[model]
    return round(input_tokens / 1e6 * price_in + output_tokens / 1e6 * price_out, 4)


class LLMClient(ABC):
    """Minimal interface every dimension module and Gateway gate relies on."""

    model_name = "unknown"

    @abstractmethod
    def complete(self, system_prompt: str, user_prompt: str) -> str:
        """Return the model's text response to user_prompt, given system_prompt."""
        raise NotImplementedError

    def _record_call(self, input_tokens: int = 0, output_tokens: int = 0, stop_reason=None,
                     served_model=None) -> None:
        # list.append is atomic in CPython, so parallel dimension calls can
        # record usage safely; setdefault guards the first call.
        self.__dict__.setdefault("calls", []).append(
            {"input_tokens": input_tokens, "output_tokens": output_tokens, "stop_reason": stop_reason,
             "served_model": served_model}
        )

    def reset_usage(self) -> None:
        self.__dict__["calls"] = []

    def usage(self) -> dict:
        """Totals since the client was created or reset_usage() was last called."""
        calls = self.__dict__.get("calls", [])
        tokens_in = sum(c["input_tokens"] for c in calls)
        tokens_out = sum(c["output_tokens"] for c in calls)
        return {
            "model": self.model_name,
            "calls": len(calls),
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "truncated_calls": sum(1 for c in calls if c["stop_reason"] == "max_tokens"),
            # The model id the provider reports for each response, which can be
            # more specific than the alias requested. Recorded for the
            # reproducibility package (model and version records).
            "served_models": sorted({c.get("served_model") for c in calls if c.get("served_model")}),
            "estimated_cost_usd": estimate_cost_usd(self.model_name, tokens_in, tokens_out),
        }


class MockLLMClient(LLMClient):
    """Deterministic stand-in for a real model.

    Does not call any network API. Returns a clearly-labeled synthetic
    response that echoes back enough of the input to be useful for testing
    wiring (did the right scenario text and grounding reach this call?)
    without ever being mistaken for real model output -- every response is
    prefixed with [MOCK RESPONSE] for exactly that reason.
    """

    model_name = "mock"

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        self._record_call()
        preview = user_prompt.strip().replace("\n", " ")
        if len(preview) > 200:
            preview = preview[:200] + "..."
        return (
            "[MOCK RESPONSE -- no real model was called. This output exists only "
            "to prove the pipeline wiring works end to end; it is not an actual "
            "analysis of the scenario below and must never be presented to a "
            "decision-maker as real advice.]\n\n"
            f"System prompt length: {len(system_prompt)} chars.\n"
            f"User prompt preview: \"{preview}\""
        )


TRUNCATION_NOTICE = (
    "[OUTPUT TRUNCATED: the model hit its output limit before finishing this "
    "section. Treat the text above as incomplete. Raise ARISTOTLE_MAX_TOKENS "
    "and rerun.]"
)


def mark_if_truncated(text: str, stop_reason: str | None) -> str:
    """Append a visible notice when a response was cut off by the token cap.

    A silently truncated section is worse than a missing one: later gates
    reason from it as if it were complete. Making the cut-off explicit lets
    both the human reader and the downstream gates see it.
    """
    if stop_reason == "max_tokens":
        return text.rstrip() + "\n\n" + TRUNCATION_NOTICE
    return text


class AnthropicLLMClient(LLMClient):
    """Thin wrapper over the real Anthropic API.

    Reads the API key from the ANTHROPIC_API_KEY environment variable
    rather than accepting it as a constructor argument, so a key is never
    accidentally hardcoded into a script or committed to version control.
    The anthropic package is imported lazily (inside __init__, not at
    module load time) so that importing this module -- and therefore the
    whole advisor package -- never requires the anthropic package to be
    installed when only MockLLMClient is in use.
    """

    # Default model, checked against the published model list on 2026-11-11.
    # Override without editing code by setting the ARISTOTLE_MODEL
    # environment variable (e.g. "claude-haiku-5-5" for the cheapest runs).
    DEFAULT_MODEL = "claude-sonnet-5-5"

    # Output cap per call. The first live run (2026-11-11) used 2048 and three
    # sections were cut off mid-sentence, so the default is now much higher.
    # Override with the ARISTOTLE_MAX_TOKENS environment variable.
    DEFAULT_MAX_TOKENS = 8000

    def __init__(self, model: str | None = None, max_tokens: int | None = None):
        model = model or os.environ.get("ARISTOTLE_MODEL") or self.DEFAULT_MODEL
        max_tokens = max_tokens or int(os.environ.get("ARISTOTLE_MAX_TOKENS") or self.DEFAULT_MAX_TOKENS)
        # A key pasted into the terminal often carries a space or a line break,
        # which the HTTP library cannot send and reports only as a "connection
        # error" (2026-11-25). Keys never contain whitespace, so strip it.
        api_key = "".join((os.environ.get("ANTHROPIC_API_KEY") or "").split())
        if not api_key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY is not set. Get a key from an Anthropic "
                "Console account (platform.claude.com) -- account creation "
                "and billing setup are steps only you can take -- then set "
                "the environment variable before selecting mode='anthropic'. "
                "Until then, use MockLLMClient (the default) to build and "
                "test the rest of the pipeline."
            )
        try:
            import anthropic
        except ImportError as exc:
            raise RuntimeError(
                "The 'anthropic' package is not installed. Run "
                "'pip install anthropic' (see requirements.txt) before using "
                "AnthropicLLMClient."
            ) from exc

        # A study run makes several hundred calls; rate limits and brief
        # overloads are expected. The SDK retries those with backoff. Both
        # settings can be overridden without editing code.
        self._client = anthropic.Anthropic(
            api_key=api_key,
            max_retries=int(os.environ.get("ARISTOTLE_MAX_RETRIES") or 6),
            timeout=float(os.environ.get("ARISTOTLE_TIMEOUT_SECONDS") or 600),
        )
        self._model = model
        self.model_name = model
        self._max_tokens = max_tokens

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        kwargs = {}
        if os.environ.get("ARISTOTLE_TEMPERATURE"):
            # Optional: a fixed low temperature reduces run-to-run variation in
            # the study. Left unset, the provider default is used.
            kwargs["temperature"] = float(os.environ["ARISTOTLE_TEMPERATURE"])
        response = self._client.messages.create(
            model=self._model,
            max_tokens=self._max_tokens,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
            **kwargs,
        )
        text = "".join(block.text for block in response.content if hasattr(block, "text"))
        stop_reason = getattr(response, "stop_reason", None)
        usage = getattr(response, "usage", None)
        self._record_call(
            input_tokens=getattr(usage, "input_tokens", 0) or 0,
            output_tokens=getattr(usage, "output_tokens", 0) or 0,
            stop_reason=stop_reason,
            served_model=getattr(response, "model", None),
        )
        return mark_if_truncated(text, stop_reason)


def get_llm_client(mode: str | None = None) -> LLMClient:
    """Factory: returns the configured LLMClient.

    mode, if given, overrides the ARISTOTLE_LLM_MODE environment variable.
    Recognized values: "mock" (default) or "anthropic". Defaulting to mock
    is deliberate -- the pipeline should never silently attempt a real,
    possibly billed API call unless mock mode is explicitly turned off.
    """
    resolved = (mode or os.environ.get("ARISTOTLE_LLM_MODE") or "mock").strip().lower()
    if resolved == "mock":
        return MockLLMClient()
    if resolved == "anthropic":
        return AnthropicLLMClient()
    raise ValueError(f"Unknown ARISTOTLE_LLM_MODE '{resolved}'; expected 'mock' or 'anthropic'.")
