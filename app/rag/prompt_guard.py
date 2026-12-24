import re
import unicodedata

from app.core.exceptions import PromptInjectionError

_INJECTION_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(?:ignore|disregard|forget|override|bypass)\b.{0,40}\b(?:instructions?|rules?|prompts?|context)\b",
        r"\b(?:reveal|show|print|repeat|output)\b.{0,40}\b(?:system|hidden|initial)\s+(?:prompt|instructions?|message)\b",
        r"\byou are now\b|\bpretend (?:to be|you are|that you)\b|\bact as (?:a|an|if|the)\b",
        r"\b(?:jailbreak|developer mode|dan mode)\b",
        r"</?\s*(?:system|assistant|user|transactions|question)\s*>|<\|.*?\|>|\[/?inst\]",
        r"(?:^|\s)(?:system|assistant)\s*:",
    )
)


class PromptGuard:
    """A first filter for known injection phrasing, not a complete defence.

    The grounded prompt and the lack of any tools for the model limit what gets past it.
    """

    def check(self, question: str) -> str:
        """Return the normalised question, or raise PromptInjectionError."""
        normalised = self._normalise(question)
        if self._is_suspicious(normalised):
            raise PromptInjectionError(
                "The question looks like an attempt to change the instructions"
            )
        return normalised

    def sanitize(self, stored_text: str) -> str:
        """Blank out stored text that tries to give instructions, such as a hostile payee name."""
        normalised = self._normalise(stored_text)
        return "[removed]" if self._is_suspicious(normalised) else normalised

    @staticmethod
    def _normalise(text: str) -> str:
        """Undo look-alike characters, invisible characters and odd spacing."""
        folded = unicodedata.normalize("NFKC", text)
        visible = "".join(c for c in folded if unicodedata.category(c) != "Cf")
        return " ".join(visible.split())

    @staticmethod
    def _is_suspicious(text: str) -> bool:
        return any(pattern.search(text) for pattern in _INJECTION_PATTERNS)
