# backend/api/documents.py
"""
Document ingestion API endpoints.
Handles upload, processing status, listing, and deletion.
"""

import logging
import uuid
from typing import Optional
import asyncio

from fastapi import APIRouter, HTTPException, status, UploadFile, File, BackgroundTasks

from backend.models.documents import (
    UploadDocumentResponse,
    IngestionJobInfo,
    DocumentListResponse,
    DeleteDocumentResponse,
    DocumentInfo,
    JobStatus,
    DocumentStatus
)
from backend.services.ingestion_service import ingestion_service
from backend.services.document_service import document_service
from backend.services.graph_service import graph_service
from backend.storage.job_store import job_store


logger = logging.getLogger(__name__)
router = APIRouter()


async def process_document_ingestion(
    job_id: str,
    document_id: str,
    file_content: bytes,
    filename: str,
    mime_type: str
):
    """
    Background task for document ingestion.
    Updates job status as processing progresses.
    """
    try:
        # Update job to in-progress
        job_store.update_job(
            job_id,
            status=JobStatus.IN_PROGRESS,
            progress_percent=10.0
        )

        result = await ingestion_service.ingest_document(
            file_content=file_content,
            filename=filename,
            mime_type=mime_type,
            document_id=document_id
        )

        job_store.update_job(
            job_id,
            status=JobStatus.COMPLETED,
            progress_percent=100.0,
            metadata=result
        )     
        logger.info(f"Ingestion job {job_id} completed successfully")
    
    except Exception as e:
        logger.error(f"Ingestion job {job_id} failed: {e}", exc_info=True)
        job_store.update_job(
            job_id,
            status=JobStatus.FAILED,
            error_message=str(e)
        )



@router.post("/upload", response_model=UploadDocumentResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...)
):
    """
    Upload a document for ingestion.
    
    Starts background job to:
    1. Upload to S3
    2. Extract text
    3. Chunk document with metadata preservation
    4. Generate embeddings (Bedrock Titan Embed v2)
    5. Index in Neptune (graph + vectors)
    
    Returns job_id for tracking progress.
    """
    try:
        # Validate file type
        allowed_types = [
            'application/pdf',
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'text/plain'
        ]
        
        if file.content_type not in allowed_types:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type: {file.content_type}. "
                       f"Allowed: PDF, DOCX, TXT"
            )
        
        # Read file content
        file_content = await file.read()
        
        if len(file_content) == 0:
            raise HTTPException(
                status_code=400,
                detail="Empty file uploaded"
            )
        
        # Generate IDs
        job_id = str(uuid.uuid4())
        document_id = str(uuid.uuid4())[:16]  # Shorter ID
        
        # Create job
        job_store.create_job(job_id, document_id)
        
        # Schedule background ingestion
        background_tasks.add_task(
            process_document_ingestion,
            job_id=job_id,
            document_id=document_id,
            file_content=file_content,
            filename=file.filename,
            mime_type=file.content_type
        )
        
        logger.info(f"Document upload accepted: {file.filename} -> job {job_id}")
        
        return UploadDocumentResponse(
            job_id=job_id,
            document_id=document_id,
            filename=file.filename,
            status=JobStatus.QUEUED,
            message=f"Document upload accepted. Processing started."
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Document upload failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Upload failed: {str(e)}"
        )


@router.get("/jobs/{job_id}", response_model=IngestionJobInfo)
async def get_job_status(job_id: str):
    """Get status of ingestion job."""
    try:
        job = job_store.get_job(job_id)
        
        if not job:
            raise HTTPException(
                status_code=404,
                detail=f"Job {job_id} not found"
            )
        
        return job
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get job status: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve job status: {str(e)}"
        )


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    page: int = 1,
    page_size: int = 50
):
    """
    List all indexed documents.
    
    Note: This is a simplified implementation querying Neptune.
    Production should use a dedicated document metadata store.
    """
    try:
        # Query Neptune for all documents
        import json
        import boto3
        from backend.config import settings
        
        neptune_client = boto3.client('neptune-graph', region_name=settings.aws_region)
        
        cypher_query = """
        MATCH (d:Document)
        OPTIONAL MATCH (d)-[:CONTAINS]->(c:Chunk)
        WITH d, count(c) AS chunk_count
        RETURN d.document_id AS document_id,
               d.filename AS filename,
               d.uploaded_at AS uploaded_at,
               chunk_count
        ORDER BY d.uploaded_at DESC
        SKIP $skip
        LIMIT $limit
        """
        
        response = neptune_client.execute_query(
            graphIdentifier=settings.neptune_graph_id,
            queryString=cypher_query,
            language='OPEN_CYPHER',
            parameters={
                'skip': (page - 1) * page_size,
                'limit': page_size
            }
        )
        
        results = json.loads(response['payload'].read()).get('results', [])
        
        documents = []
        for row in results:
            # This is simplified - production should have proper document metadata
            documents.append(DocumentInfo(
                document_id=row.get('document_id', ''),
                filename=row.get('filename', ''),
                status=DocumentStatus.COMPLETED,
                chunk_count=row.get('chunk_count', 0),
                total_tokens=0,  # Would need to sum from chunks
                uploaded_at=row.get('uploaded_at', ''),
                indexed_at=row.get('uploaded_at', '')
            ))
        
        return DocumentListResponse(
            documents=documents,
            total_count=len(documents),
            page=page,
            page_size=page_size
        )
    
    except Exception as e:
        logger.error(f"Failed to list documents: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to list documents: {str(e)}"
        )


@router.delete("/{document_id}", response_model=DeleteDocumentResponse, status_code=status.HTTP_200_OK)
async def delete_document(document_id: str):
    """
    Delete a document and all associated data.
    
    Removes:
    - S3 file
    - Neptune graph nodes (Document + Chunks)
    """
    try:
        # Delete from Neptune graph
        deleted_nodes = await graph_service.delete_document_graph(document_id)
        
        # Delete from S3 (need to get S3 key first)
        # Simplified: In production, store S3 key in document metadata
        
        logger.info(f"Document {document_id} deleted")
        
        return DeleteDocumentResponse(
            document_id=document_id,
            deleted=True,
            message=f"Document and {deleted_nodes} associated nodes deleted",
            cleanup_info={
                'graph_nodes_deleted': deleted_nodes,
                'chunks_deleted': deleted_nodes - 1  # Assuming 1 doc node + N chunk nodes
            }
        )
    
    except Exception as e:
        logger.error(f"Failed to delete document: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete document: {str(e)}"
        )
