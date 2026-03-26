# backend/api/documents.py
"""
Document ingestion API endpoints.
Handles upload, processing status, listing, and deletion.
"""

import logging
import uuid
import hashlib
from typing import List

from fastapi import APIRouter, HTTPException, status, UploadFile, File, BackgroundTasks

from backend.models.documents import (
    UploadDocumentResponse,
    BatchUploadResponse,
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
from backend.config import get_boto3_client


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



@router.post("/upload", response_model=BatchUploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...)
):
    """
    Upload one or more documents for ingestion.
    
    Starts background job for each file to:
    1. Upload to S3
    2. Extract text
    3. Chunk document with metadata preservation
    4. Generate embeddings (Bedrock Cohere Embed v4)
    5. Index in Neptune (graph + vectors)
    
    Supports batch upload of multiple PDFs, DOCX, and TXT files.
    Returns batch results with individual job_ids for tracking progress.
    """
    allowed_types = [
        'application/pdf',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'text/plain'
    ]
    
    results = []
    successful = 0
    duplicates = 0
    failed = 0
    
    for file in files:
        try:
            # Validate file type
            if file.content_type not in allowed_types:
                logger.warning(f"Unsupported file type for {file.filename}: {file.content_type}")
                results.append(UploadDocumentResponse(
                    job_id="",
                    document_id="",
                    filename=file.filename,
                    status=JobStatus.FAILED,
                    message=f"Unsupported file type: {file.content_type}. Allowed: PDF, DOCX, TXT"
                ))
                failed += 1
                continue
            
            # Read file content
            file_content = await file.read()
            
            if len(file_content) == 0:
                logger.warning(f"Empty file uploaded: {file.filename}")
                results.append(UploadDocumentResponse(
                    job_id="",
                    document_id="",
                    filename=file.filename,
                    status=JobStatus.FAILED,
                    message="Empty file"
                ))
                failed += 1
                continue
            
            # Compute checksum and check for duplicates
            checksum = hashlib.md5(file_content).hexdigest()
            existing_doc = await graph_service.find_document_by_checksum(checksum)
            
            if existing_doc:
                logger.info(f"Duplicate document detected: {file.filename} (checksum: {checksum})")
                results.append(UploadDocumentResponse(
                    job_id="",
                    document_id=existing_doc['document_id'],
                    filename=file.filename,
                    status=JobStatus.COMPLETED,
                    message=f"Duplicate (uploaded: {existing_doc.get('uploaded_at', 'N/A')}). "
                           f"Contains {existing_doc.get('chunk_count', 0)} chunks."
                ))
                duplicates += 1
                continue
            
            # Generate IDs for new document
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
            
            results.append(UploadDocumentResponse(
                job_id=job_id,
                document_id=document_id,
                filename=file.filename,
                status=JobStatus.QUEUED,
                message="Processing started"
            ))
            successful += 1
        
        except Exception as e:
            logger.error(f"Failed to process {file.filename}: {e}", exc_info=True)
            results.append(UploadDocumentResponse(
                job_id="",
                document_id="",
                filename=file.filename,
                status=JobStatus.FAILED,
                message=f"Error: {str(e)}"
            ))
            failed += 1
    
    logger.info(
        f"Batch upload completed: {len(files)} total, "
        f"{successful} queued, {duplicates} duplicates, {failed} failed"
    )
    
    return BatchUploadResponse(
        total_files=len(files),
        successful=successful,
        duplicates=duplicates,
        failed=failed,
        results=results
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
        from backend.config import settings
        
        neptune_client = get_boto3_client('neptune-graph')
        
        # First, get total count
        count_query = """
        MATCH (d:Document)
        RETURN count(d) AS total_count
        """
        
        count_response = neptune_client.execute_query(
            graphIdentifier=settings.neptune_graph_id,
            queryString=count_query,
            language='OPEN_CYPHER',
            parameters={}
        )
        
        count_results = json.loads(count_response['payload'].read()).get('results', [])
        total_count = count_results[0].get('total_count', 0) if count_results else 0
        
        # Then get paginated documents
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
            # Parse datetime strings
            from datetime import datetime
            uploaded_at_str = row.get('uploaded_at', '')
            try:
                # Parse the ISO string to datetime object
                uploaded_at = datetime.fromisoformat(uploaded_at_str.replace('Z', '+00:00')) if uploaded_at_str else datetime.utcnow()
            except Exception:
                uploaded_at = datetime.utcnow()
            
            # This is simplified - production should have proper document metadata
            documents.append(DocumentInfo(
                document_id=row.get('document_id', ''),
                filename=row.get('filename', ''),
                status=DocumentStatus.COMPLETED,
                chunk_count=row.get('chunk_count', 0),
                total_tokens=0,  # Would need to sum from chunks
                uploaded_at=uploaded_at,
                indexed_at=uploaded_at_str if uploaded_at_str else None,
                metadata=None  # Explicitly set to None since it's now optional
            ))
        
        return DocumentListResponse(
            documents=documents,
            total_count=total_count,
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
