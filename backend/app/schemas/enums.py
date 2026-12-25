"""Domain enumerations. SCHEMA_CONTRACT.md §2, DOMAIN_MODEL.md §5.

SC-011: UPPER_SNAKE for machine-facing codes (failure/refusal/audit-action), lower_snake for
state/mode values that are rendered. DB-007: the database stores these as `text` with a CHECK
constraint, never a Postgres ENUM type — these Python enums are the application-side mirror.
"""

from enum import Enum


class UserRole(str, Enum):
    ADMIN = "admin"
    MEMBER = "member"


class DocumentStatus(str, Enum):
    PENDING = "pending"
    EXTRACTING = "extracting"
    CHUNKING = "chunking"
    EMBEDDING = "embedding"
    INDEXED = "indexed"
    FAILED = "failed"


class DocumentFormat(str, Enum):
    PDF = "pdf"
    DOCX = "docx"


class JobState(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class IngestionStage(str, Enum):
    EXTRACT = "extract"
    CHUNK = "chunk"
    EMBED = "embed"
    FINALIZE = "finalize"


class IngestionFailureCode(str, Enum):
    EXTRACTION_PARSER_ERROR = "EXTRACTION_PARSER_ERROR"
    EXTRACTION_ENCRYPTED_DOCUMENT = "EXTRACTION_ENCRYPTED_DOCUMENT"
    EXTRACTION_NO_TEXT_LAYER = "EXTRACTION_NO_TEXT_LAYER"
    EXTRACTION_EMPTY_DOCUMENT = "EXTRACTION_EMPTY_DOCUMENT"
    CHUNKING_PRODUCED_NO_CHUNKS = "CHUNKING_PRODUCED_NO_CHUNKS"
    EMBEDDING_PROVIDER_ERROR = "EMBEDDING_PROVIDER_ERROR"
    EMBEDDING_DIMENSION_MISMATCH = "EMBEDDING_DIMENSION_MISMATCH"
    STORAGE_UNAVAILABLE = "STORAGE_UNAVAILABLE"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class AnswerStatus(str, Enum):
    ANSWERED = "answered"
    INSUFFICIENT_CONTEXT = "insufficient_context"


class RefusalCode(str, Enum):
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    NO_CANDIDATES = "NO_CANDIDATES"
    EMPTY_CORPUS = "EMPTY_CORPUS"
    NO_VALID_CITATIONS = "NO_VALID_CITATIONS"


class MatchedBy(str, Enum):
    VECTOR = "vector"
    KEYWORD = "keyword"
    BOTH = "both"


class DocumentSort(str, Enum):
    UPLOADED_AT_DESC = "uploaded_at_desc"
    UPLOADED_AT_ASC = "uploaded_at_asc"
    FILENAME_ASC = "filename_asc"


class AuditAction(str, Enum):
    """DOMAIN_MODEL.md §4.7."""

    DOCUMENT_UPLOADED = "document.uploaded"
    DOCUMENT_INDEXED = "document.indexed"
    DOCUMENT_FAILED = "document.failed"
    DOCUMENT_DELETED = "document.deleted"
    DOCUMENT_REPROCESS_REQUESTED = "document.reprocess_requested"
    DOCUMENT_ORIGINAL_PURGED = "document.original_purged"
    ANSWER_QUESTION_REDACTED = "answer.question_redacted"
    ANSWER_CREATED = "answer.created"
    ANSWER_REFUSED = "answer.refused"
    SECURITY_REJECTED_UPLOAD = "security.rejected_upload"
    AUTH_LOGIN_SUCCEEDED = "auth.login_succeeded"
    AUTH_LOGIN_FAILED = "auth.login_failed"


class AuditTargetType(str, Enum):
    DOCUMENT = "document"
    ANSWER = "answer"
    USER = "user"
    SYSTEM = "system"
