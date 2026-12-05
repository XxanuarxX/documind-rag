"""Domain exceptions. Routes translate them to HTTP responses via ``status_code``."""


class DocuMindError(Exception):
    """Base class for expected, user-facing failures."""

    status_code: int = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class UnsupportedFileTypeError(DocuMindError):
    status_code = 415


class FileTooLargeError(DocuMindError):
    status_code = 413


class EmptyDocumentError(DocuMindError):
    status_code = 422


class CorruptDocumentError(DocuMindError):
    status_code = 422


class DocumentNotFoundError(DocuMindError):
    status_code = 404


class EmbeddingError(DocuMindError):
    """The embedding provider failed or returned an unexpected payload."""

    status_code = 502


class GenerationError(DocuMindError):
    """The generative model failed or returned an empty answer."""

    status_code = 502
