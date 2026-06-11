from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from open_vibers.config import AppConfig, get_config
from open_vibers.db import Database, get_db
from open_vibers.models import Lifecycle, ProjectSummary, Settings
from open_vibers.summarizer.code_changes import hints_to_fallback_implementation
from open_vibers.summarizer.localize import (
    LOCALIZE_SYSTEM_PROMPT,
    build_localize_user_prompt,
    items_need_localization,
)
from open_vibers.summarizer.prompt import (
    COMPRESS_IMPLEMENTATIONS_SYSTEM_PROMPT,
    SUMMARY_SYSTEM_PROMPT,
    build_compress_user_prompt,
    build_user_prompt,
)

logger = logging.getLogger(__name__)

_FAILURE_SUMMARY_MARKERS = ("摘要生成失败", "尚未配置 LLM", "摘要解析失败")


def is_failure_progress_summary(text: str | None) -> bool:
    if not text:
        return False
    return any(marker in text for marker in _FAILURE_SUMMARY_MARKERS)


def normalize_implementations(
    items: list | None,
    *,
    fallback_summary: str | None = None,
) -> list[str]:
    out: list[str] = []
    for item in items or []:
        text = str(item).strip()
        if not text:
            continue
        out.append(text)
        if len(out) >= 3:
            break
    if not out and fallback_summary:
        text = fallback_summary.strip()
        if text and not is_failure_progress_summary(text):
            out.append(text)
    return out


def merge_implementation_candidates(
    old: ProjectSummary,
    new: ProjectSummary,
    *,
    extra_hints: list[str] | None = None,
    limit: int = 8,
) -> list[str]:
    """累积新旧实现记录，新内容优先，去重后供压缩。"""
    seen: set[str] = set()
    out: list[str] = []
    for item in (
        list(new.recent_implementations)
        + list(new.completed)
        + list(extra_hints or [])
        + list(old.recent_implementations)
    ):
        text = str(item).strip()
        if not text or text in seen:
            continue
        seen.add(text)
        out.append(text)
        if len(out) >= limit:
            break
    return out


def has_valid_progress(summary: ProjectSummary | None) -> bool:
    if not summary:
        return False
    if summary.recent_implementations:
        return True
    if summary.progress_summary and not is_failure_progress_summary(
        summary.progress_summary
    ):
        return True
    return False


def normalize_llm_base_url(base_url: str) -> str:
    """OpenAI 兼容 API 根路径，例如 http://host:8091/v1（不含 /chat/completions）。"""
    url = base_url.strip().rstrip("/")
    if not url:
        return ""
    if url.endswith("/chat/completions"):
        url = url.rsplit("/chat/completions", 1)[0].rstrip("/")
    while url.endswith("/v1/v1"):
        url = url[:-len("/v1")]
    if not url.endswith("/v1"):
        url = url + "/v1"
    return url


def normalize_chat_completions_url(base_url: str) -> str:
    base = normalize_llm_base_url(base_url)
    return base + "/chat/completions"


class LLMSummarizer:
    def __init__(self, config: AppConfig | None = None, db: Database | None = None):
        self.config = config or get_config()
        self.db = db or get_db(self.config)
        self.last_error: str | None = None

    def _llm_settings(self, settings: Settings | None = None) -> Settings:
        return settings or self.db.get_settings()

    @staticmethod
    def settings_ready(s: Settings) -> bool:
        if not s.llm_base_url or not s.llm_model:
            return False
        if s.llm_provider == "ollama":
            return True
        if s.llm_api_key:
            return True
        host = s.llm_base_url
        if "localhost" in host or "127.0.0.1" in host:
            return True
        if re.search(r"://(10\.|172\.(1[6-9]|2\d|3\d)\.|192\.168\.)", host):
            return True
        return False

    def is_configured(self) -> bool:
        return self.settings_ready(self._llm_settings())

    def test_connection(self, settings: Settings | None = None) -> dict[str, Any]:
        self.last_error = None
        s = self._llm_settings(settings)
        if not self.settings_ready(s):
            msg = "请填写 Base URL 和 Model"
            self.last_error = msg
            return {"ok": False, "error": msg}
        url = self._request_url(s)
        try:
            reply = self._ping(s)
            return {
                "ok": True,
                "url": url,
                "model": s.llm_model,
                "reply": reply.strip()[:200],
            }
        except Exception as exc:
            self.last_error = str(exc)
            logger.warning("LLM test failed: %s", exc)
            return {"ok": False, "error": str(exc), "url": url, "model": s.llm_model}

    def summarize(
        self,
        project_path: str,
        new_messages: list[dict],
        previous_summary: ProjectSummary | None,
        native_recaps: list[str],
        sources: list[str],
        *,
        code_change_hints: list[str] | None = None,
        prompt_messages: list[dict] | None = None,
    ) -> ProjectSummary | None:
        self.last_error = None
        hints = list(code_change_hints or [])
        llm_messages = prompt_messages if prompt_messages is not None else new_messages
        if (
            not llm_messages
            and not native_recaps
            and not hints
        ):
            return previous_summary
        if not self.is_configured():
            self.last_error = "LLM 未配置：请填写 Base URL、Model 和 API Key"
            return self._summary_on_failure(previous_summary, sources, "尚未配置 LLM，无法生成会话摘要。")

        prev_dict = previous_summary.model_dump(mode="json") if previous_summary else None
        user_prompt = build_user_prompt(
            project_path,
            llm_messages,
            prev_dict,
            native_recaps,
            hints,
        )
        try:
            raw = self._call_llm(user_prompt)
            data = self._parse_json(raw)
            if not data:
                self.last_error = "LLM 返回无法解析为 JSON"
                return self._summary_on_failure(
                    previous_summary, sources, "摘要解析失败，请稍后重试。"
                )
            summary = self._summary_from_llm_data(data, sources)
            summary = self._ensure_chinese_summary(summary)
            summary = self._apply_code_change_fallback(summary, hints)
            if previous_summary:
                summary = self._merge_summaries(previous_summary, summary)
            return summary
        except Exception as exc:
            self.last_error = str(exc)
            logger.warning("LLM summarize failed: %s", exc)
            return self._summary_on_failure(
                previous_summary, sources, f"摘要生成失败（{exc}），保留上次摘要。"
            )

    def _summary_from_llm_data(self, data: dict[str, Any], sources: list[str]) -> ProjectSummary:
        lifecycle = data.get("suggested_lifecycle")
        lifecycle_enum = None
        if lifecycle and isinstance(lifecycle, str):
            try:
                lifecycle_enum = Lifecycle(lifecycle)
            except ValueError:
                lifecycle_enum = None
        progress = (data.get("progress_summary") or "").strip()
        implementations = normalize_implementations(
            data.get("recent_implementations"),
            fallback_summary=progress or None,
        )
        if not implementations and data.get("recent_features"):
            implementations = normalize_implementations(data.get("recent_features"))
        return ProjectSummary(
            progress_summary=None,
            recent_implementations=implementations,
            recent_features=[],
            in_progress=(data.get("in_progress") or [])[:3],
            completed=(data.get("completed") or [])[:3],
            blockers=(data.get("blockers") or [])[:3],
            suggested_lifecycle=lifecycle_enum,
            confidence=float(data.get("confidence", 0.6)),
            sources=sources,
        )

    def _summary_on_failure(
        self,
        previous: ProjectSummary | None,
        sources: list[str],
        note: str,
    ) -> ProjectSummary | None:
        if (
            previous
            and has_valid_progress(previous)
        ):
            return previous
        merged_sources = sources or (previous.sources if previous else [])
        return ProjectSummary(
            progress_summary=None,
            recent_implementations=[],
            confidence=0.0,
            sources=merged_sources,
        )

    def _request_url(self, s: Settings) -> str:
        if s.llm_provider == "ollama":
            return s.llm_base_url.rstrip("/") + "/api/chat"
        return normalize_chat_completions_url(s.llm_base_url)

    def _ping(self, s: Settings) -> str:
        messages = [{"role": "user", "content": "请只回复：pong"}]
        if s.llm_provider == "ollama":
            payload = {
                "model": s.llm_model,
                "messages": messages,
                "stream": False,
            }
            with httpx.Client(timeout=30.0) as client:
                resp = client.post(self._request_url(s), json=payload)
                resp.raise_for_status()
                return resp.json().get("message", {}).get("content", "")
        payload = {
            "model": s.llm_model,
            "messages": messages,
            "max_tokens": 32,
            "temperature": 0,
        }
        headers: dict[str, str] = {}
        if s.llm_api_key:
            headers["Authorization"] = f"Bearer {s.llm_api_key}"
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(self._request_url(s), json=payload, headers=headers)
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]

    def _call_llm(
        self,
        user_prompt: str,
        settings: Settings | None = None,
        *,
        system_prompt: str = SUMMARY_SYSTEM_PROMPT,
        temperature: float = 0.2,
    ) -> str:
        s = self._llm_settings(settings)
        if s.llm_provider == "ollama":
            url = self._request_url(s)
            payload = {
                "model": s.llm_model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "stream": False,
            }
            with httpx.Client(timeout=120.0) as client:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                return resp.json().get("message", {}).get("content", "")
        url = self._request_url(s)
        payload = {
            "model": s.llm_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
        }
        headers: dict[str, str] = {}
        if s.llm_api_key:
            headers["Authorization"] = f"Bearer {s.llm_api_key}"
        with httpx.Client(timeout=120.0) as client:
            resp = client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]

    def _compress_implementations(self, candidates: list[str]) -> list[str]:
        if len(candidates) <= 1:
            return candidates[:3]
        user_prompt = build_compress_user_prompt(candidates)
        try:
            raw = self._call_llm(
                user_prompt,
                system_prompt=COMPRESS_IMPLEMENTATIONS_SYSTEM_PROMPT,
                temperature=0.1,
            )
            data = self._parse_json(raw)
            if data:
                compressed = normalize_implementations(
                    data.get("recent_implementations")
                )
                if compressed:
                    return self._ensure_chinese_phrases(compressed)
        except Exception as exc:
            logger.warning("Compress implementations failed: %s", exc)
        return candidates[:3]

    def _localize_phrases(self, items: list[str]) -> list[str] | None:
        if not items:
            return items
        user_prompt = build_localize_user_prompt(items)
        try:
            raw = self._call_llm(
                user_prompt,
                system_prompt=LOCALIZE_SYSTEM_PROMPT,
                temperature=0.1,
            )
            data = self._parse_json(raw)
            if not data:
                return None
            localized = [
                str(item).strip()
                for item in (data.get("items") or [])
                if str(item).strip()
            ]
            if len(localized) != len(items):
                logger.warning(
                    "Localize phrase count mismatch: %d vs %d",
                    len(localized),
                    len(items),
                )
                return None
            return localized
        except Exception as exc:
            logger.warning("Localize phrases failed: %s", exc)
            return None

    def _ensure_chinese_phrases(self, items: list[str]) -> list[str]:
        if not items or not items_need_localization(items):
            return items
        if not self.is_configured():
            return items
        localized = self._localize_phrases(items)
        return localized or items

    def _ensure_chinese_summary(self, summary: ProjectSummary) -> ProjectSummary:
        fields: dict[str, list[str]] = {
            "recent_implementations": list(summary.recent_implementations),
            "in_progress": list(summary.in_progress),
            "blockers": list(summary.blockers),
            "completed": list(summary.completed),
        }
        indexed: list[tuple[str, int, str]] = []
        texts: list[str] = []
        for name, items in fields.items():
            for index, item in enumerate(items):
                text = item.strip()
                if text:
                    indexed.append((name, index, text))
                    texts.append(text)
        if not texts or not items_need_localization(texts):
            return summary
        if not self.is_configured():
            return summary
        localized = self._localize_phrases(texts)
        if not localized:
            return summary
        for (name, index, _), text in zip(indexed, localized):
            fields[name][index] = text
        return summary.model_copy(update=fields)

    @staticmethod
    def _parse_json(text: str) -> dict[str, Any] | None:
        text = text.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", text, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group(0))
                except json.JSONDecodeError:
                    return None
        return None

    @staticmethod
    def _apply_code_change_fallback(
        summary: ProjectSummary, hints: list[str]
    ) -> ProjectSummary:
        if not hints:
            return summary
        if summary.recent_implementations or summary.completed:
            return summary
        fallback = hints_to_fallback_implementation(hints)
        if not fallback:
            return summary
        return summary.model_copy(update={"completed": [fallback]})

    def _merge_summaries(
        self,
        old: ProjectSummary,
        new: ProjectSummary,
        *,
        extra_hints: list[str] | None = None,
    ) -> ProjectSummary:
        def merge_list(a: list[str], b: list[str], limit: int = 6) -> list[str]:
            seen: set[str] = set()
            out: list[str] = []
            for item in b + a:
                key = item.strip()
                if key and key not in seen:
                    seen.add(key)
                    out.append(key)
            return out[:limit]

        candidates = merge_implementation_candidates(old, new, extra_hints=extra_hints)
        if candidates:
            if len(candidates) >= 2:
                compressed = self._compress_implementations(candidates)
                implementations = compressed if compressed else candidates[:3]
            else:
                implementations = candidates[:3]
        else:
            implementations = list(old.recent_implementations)
        implementations = implementations[:3]

        lifecycle = new.suggested_lifecycle or old.suggested_lifecycle
        confidence = max(new.confidence, old.confidence * 0.5)
        return self._ensure_chinese_summary(
            ProjectSummary(
                progress_summary=None,
                recent_implementations=implementations,
                recent_features=[],
                in_progress=merge_list(old.in_progress, new.in_progress, 3),
                completed=[],
                blockers=merge_list(old.blockers, new.blockers, 3),
                suggested_lifecycle=lifecycle,
                confidence=confidence,
                sources=list(dict.fromkeys(new.sources + old.sources)),
                implemented_uncommitted=new.implemented_uncommitted
                or old.implemented_uncommitted,
            )
        )
