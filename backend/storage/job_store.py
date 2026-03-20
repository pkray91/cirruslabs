# backend/storage/job_store.py
"""
In-memory job tracking for document ingestion background tasks.
In production, use Redis or DynamoDB for persistence.
"""

import logging
from typing import Dict, Optional
from datetime import datetime
from enum import Enum

from backend.models.documents import IngestionJobInfo, JobStatus


logger = logging.getLogger(__name__)


class JobStore:
    """In-memory storage for background job tracking."""
    
    def __init__(self):
        self._jobs: Dict[str, IngestionJobInfo] = {}
    
    def create_job(
        self,
        job_id: str,
        document_id: str
    ) -> IngestionJobInfo:
        """Create a new ingestion job."""
        job = IngestionJobInfo(
            job_id=job_id,
            document_id=document_id,
            status=JobStatus.QUEUED,
            progress_percent=0.0,
            started_at=datetime.utcnow(),
            metadata={}
        )
        self._jobs[job_id] = job
        logger.info(f"Created job: {job_id} for document: {document_id}")
        return job
    
    def get_job(self, job_id: str) -> Optional[IngestionJobInfo]:
        """Get job by ID."""
        return self._jobs.get(job_id)
    
    def update_job(
        self,
        job_id: str,
        status: Optional[JobStatus] = None,
        progress_percent: Optional[float] = None,
        error_message: Optional[str] = None,
        metadata: Optional[Dict] = None
    ):
        """Update job status and metadata."""
        job = self._jobs.get(job_id)
        if not job:
            logger.warning(f"Job not found: {job_id}")
            return
        
        if status:
            job.status = status
        if progress_percent is not None:
            job.progress_percent = progress_percent
        if error_message:
            job.error_message = error_message
        if metadata:
            job.metadata.update(metadata)
        
        if status in [JobStatus.COMPLETED, JobStatus.FAILED]:
            job.completed_at = datetime.utcnow()
        
        logger.info(
            f"Job {job_id} updated: status={job.status}, progress={job.progress_percent}%"
        )
    
    def delete_job(self, job_id: str):
        """Delete a job."""
        if job_id in self._jobs:
            del self._jobs[job_id]
            logger.info(f"Deleted job: {job_id}")


# Global job store instance
job_store = JobStore()
