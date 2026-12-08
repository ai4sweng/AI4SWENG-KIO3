"""
client.py
─────────
LLM client abstractions for WirePlanner.

Mirrors ArchPlanner's client.py exactly, with `generate_architectures`
renamed to `generate_wireframes`.

Supported providers:
  GeminiClient    — Google Gemini via google-genai
  OpenAIClient    — OpenAI (or any OpenAI-compatible endpoint)
  HuggingFaceClient — local inference via transformers + xgrammar (stub)
  MockClient      — deterministic mock for unit tests
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod

from .openai_strict import drop_nulls, to_strict_schema


class LLMClient(ABC):
    """Abstract base for all LLM provider clients."""

    @abstractmethod
    def generate_wireframes(
        self,
        prompt: str,
        *,
        n_candidates: int = 1,
        temperature: float = 0.4,
        schema: dict | None = None,
    ) -> list[str]:
        """
        Generate n_candidates wireframe spec JSON strings from the prompt.

        Args:
            prompt:       The assembled generation or refinement prompt.
            n_candidates: Number of independent candidates to generate.
            temperature:  Sampling temperature (lower = more deterministic).
            schema:       Optional JSON Schema dict for constrained generation.

        Returns:
            A list of raw strings (JSON text, possibly with markdown fences).
        """


class GeminiClient(LLMClient):
    """Google Gemini client via the google-genai SDK."""

    def __init__(
        self,
        model_name: str = "gemini-1.5-pro",
        api_key: str | None = None,
    ) -> None:
        api_key = api_key or os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError(
                "GEMINI_API_KEY not found in environment or passed explicitly."
            )
        from google import genai  # noqa: PLC0415

        self.client = genai.Client(api_key=api_key)
        self.model_name = model_name

    def generate_wireframes(
        self,
        prompt: str,
        *,
        n_candidates: int = 1,
        temperature: float = 0.4,
        schema: dict | None = None,
    ) -> list[str]:
        from google.genai import types  # noqa: PLC0415

        config = types.GenerateContentConfig(
            temperature=temperature,
            response_mime_type="application/json" if schema else "text/plain",
            response_json_schema=schema,
        )
        results: list[str] = []
        for _ in range(n_candidates):
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=config,
            )
            results.append(response.text)
        return results


class OpenAIClient(LLMClient):
    """OpenAI client (also works with any OpenAI-compatible base_url)."""

    def __init__(
        self,
        model_name: str = "gpt-4o",
        api_key: str | None = None,
        base_url: str | None = None,
        schema_mode: str = "strict",
        supports_n: bool = True,
    ) -> None:
        api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError(
                "OPENAI_API_KEY not found in environment or passed explicitly."
            )
        from openai import OpenAI  # noqa: PLC0415

        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model_name = model_name
        self.schema_mode = schema_mode
        self.supports_n = supports_n

    def generate_wireframes(
        self,
        prompt: str,
        *,
        n_candidates: int = 1,
        temperature: float = 0.4,
        schema: dict | None = None,
    ) -> list[str]:
        base_kwargs: dict = {
            "model": self.model_name,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
        }
        if schema and self.schema_mode != "none":
            if self.schema_mode == "json_object":
                base_kwargs["response_format"] = {"type": "json_object"}
            else:
                base_kwargs["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "wireframe_output",
                        "schema": to_strict_schema(schema),
                        "strict": self.schema_mode == "strict",
                    },
                }

        if self.supports_n or n_candidates == 1:
            response = self.client.chat.completions.create(
                **base_kwargs, n=n_candidates
            )
            contents = [
                choice.message.content
                for choice in response.choices
                if choice.message.content
            ]
        else:
            contents = []
            for _ in range(n_candidates):
                response = self.client.chat.completions.create(**base_kwargs, n=1)
                contents.extend(
                    choice.message.content
                    for choice in response.choices
                    if choice.message.content
                )

        if schema and self.schema_mode in ("strict", "json_schema"):
            return [drop_nulls(c) for c in contents]
        return contents


class HuggingFaceClient(LLMClient):
    """
    Local inference via HuggingFace transformers + xgrammar constrained decoding.
    Requires: pip install transformers torch xgrammar
    """

    def __init__(
        self,
        model_name: str = "HuggingFaceTB/SmolLM2-1.7B-Instruct",
        api_key: str | None = None,
        device: str | None = None,
        max_new_tokens: int = 4096,
    ) -> None:
        try:
            import torch
            from transformers import AutoTokenizer, AutoModelForCausalLM
            import xgrammar as xgr
            from huggingface_hub import model_info as hf_model_info  # noqa: F401 (availability check)
        except ImportError as exc:
            raise ImportError(
                "transformers, torch, xgrammar, and huggingface_hub are required for "
                "HuggingFaceClient. Install them with: "
                "pip install transformers torch xgrammar huggingface_hub"
            ) from exc

        api_key = api_key or os.getenv("HUGGINGFACE_API_KEY")
        self.model_name = model_name
        self.max_new_tokens = max_new_tokens
        self.xgr = xgr

        if device is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"
            if torch.backends.mps.is_available():
                device = "mps"
        self.device = device

        self.tokenizer = AutoTokenizer.from_pretrained(model_name, token=api_key)
        self.model = AutoModelForCausalLM.from_pretrained(
            model_name, device_map=device, token=api_key, dtype="auto"
        )
        tokenizer_info = xgr.TokenizerInfo.from_huggingface(
            self.tokenizer, vocab_size=self.model.config.vocab_size
        )
        self.grammar_compiler = xgr.GrammarCompiler(tokenizer_info)

    def generate_wireframes(
        self,
        prompt: str,
        *,
        n_candidates: int = 1,
        temperature: float = 0.4,
        schema: dict | None = None,
    ) -> list[str]:
        messages = [{"role": "user", "content": prompt}]
        text = self.tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        model_inputs = self.tokenizer(text, return_tensors="pt").to(self.device)

        logits_processors = []
        if schema:
            compiled = self.grammar_compiler.compile_json_schema(schema)
            logits_processors.append(self.xgr.contrib.hf.LogitsProcessor(compiled))

        generated_ids = self.model.generate(
            **model_inputs,
            max_new_tokens=self.max_new_tokens,
            temperature=temperature,
            num_return_sequences=n_candidates,
            do_sample=True,
            logits_processor=logits_processors,
        )
        input_len = len(model_inputs.input_ids[0])
        results: list[str] = []
        for i in range(generated_ids.shape[0]):
            output_ids = generated_ids[i][input_len:]
            results.append(self.tokenizer.decode(output_ids, skip_special_tokens=True))
        return results[:n_candidates]


class MockClient(LLMClient):
    """
    Deterministic mock client for unit tests.
    Returns pre-configured responses without making any API calls.
    """

    def __init__(self, responses: list[str] | None = None) -> None:
        self.responses = responses or ["{}"]
        self.call_count = 0

    def generate_wireframes(
        self,
        prompt: str,
        *,
        n_candidates: int = 1,
        temperature: float = 0.4,
        schema: dict | None = None,
    ) -> list[str]:
        self.call_count += 1
        return (self.responses * n_candidates)[:n_candidates]
