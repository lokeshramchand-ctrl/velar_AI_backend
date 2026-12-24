"""Every expected failure. The API turns each one into its status code and message."""


class VelarError(Exception):
    status_code = 500


class AuthenticationError(VelarError):
    status_code = 401


class PromptInjectionError(VelarError):
    status_code = 400


class DuplicateStatementError(VelarError):
    status_code = 409


class FileTooLargeError(VelarError):
    status_code = 413


class StatementParseError(VelarError):
    status_code = 422


class ReconciliationError(VelarError):
    status_code = 422


class EmbeddingError(VelarError):
    status_code = 503


class LLMError(VelarError):
    status_code = 503
