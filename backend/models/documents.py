# backend/models/documents.py
"""
Pydantic models for document ingestion API.
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field
from enum import Enum


class DocumentStatus(str, Enum):
    """Document processing status."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class JobStatus(str, Enum):
    """Ingestion job status."""
    QUEUED = "queued"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


class DocumentMetadata(BaseModel):
    """Metadata extracted from document."""
    filename: str
    file_size_bytes: int
    mime_type: str
    page_count: Optional[int] = None
    section_count: Optional[int] = None
    uploaded_at: datetime = Field(default_factory=datetime.utcnow)
    s3_key: str
    s3_bucket: str


class DocumentChunk(BaseModel):
    """A single document chunk with metadata."""
    chunk_id: str
    chunk_index: int
    content: str
    token_count: int
    embedding_vector: Optional[List[float]] = None
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="chunk_index, source_document, section_header, page_number"
    )


class DocumentInfo(BaseModel):
    """Information about an indexed document."""
    document_id: str
    filename: str
    status: DocumentStatus
    chunk_count: int
    total_tokens: int
    uploaded_at: datetime
    indexed_at: Optional[datetime] = None
    metadata: Optional[DocumentMetadata] = None


class UploadDocumentResponse(BaseModel):
    """Response from document upload endpoint."""
    job_id: str = Field(..., description="Job ID for tracking ingestion progress")
    document_id: str = Field(..., description="Unique document identifier")
    filename: str
    status: JobStatus
    message: str


class BatchUploadResponse(BaseModel):
    """Response from batch document upload endpoint."""
    total_files: int = Field(..., description="Total number of files uploaded")
    successful: int = Field(..., description="Number of files successfully queued")
    duplicates: int = Field(..., description="Number of duplicate files skipped")
    failed: int = Field(..., description="Number of files that failed validation")
    results: List[UploadDocumentResponse] = Field(..., description="Individual upload results")


class IngestionJobInfo(BaseModel):
    """Detailed ingestion job information."""
    job_id: str
    document_id: str
    status: JobStatus
    progress_percent: float = Field(ge=0.0, le=100.0)
    started_at: datetime
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="chunks_processed, embeddings_created, graph_nodes_added, etc."
    )


class DocumentListResponse(BaseModel):
    """Response containing list of documents."""
    documents: List[DocumentInfo]
    total_count: int
    page: int = 1
    page_size: int = 50


class DeleteDocumentResponse(BaseModel):
    """Response from document deletion."""
    document_id: str
    deleted: bool
    message: str
    cleanup_info: Dict[str, int] = Field(
        default_factory=dict,
        description="chunks_deleted, vectors_deleted, graph_nodes_deleted"
    )
