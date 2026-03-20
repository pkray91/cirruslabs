# backend/services/ingestion_service.py
"""
Document ingestion pipeline.
Orchestrates: upload → chunk → embed → index (Neptune graph + vectors).
"""

import logging
from typing import List, Dict, Any, BinaryIO
from datetime import datetime
from backend.services.neptune_vector_service import neptune_vector_service

import hashlib
import io
import re

from langchain_aws import BedrockEmbeddings
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core import Document as LlamaDocument
import boto3
import tiktoken

# Document parsers
from pypdf import PdfReader
from docx import Document as DocxDocument

from backend.config import settings
from backend.models.documents import (
    DocumentChunk,
    DocumentMetadata,
    DocumentStatus,
    JobStatus,
    DocumentInfo
)
from backend.services.document_service import document_service
from backend.services.graph_service import graph_service
from backend.services.neptune_vector_service import neptune_vector_service


logger = logging.getLogger(__name__)


class IngestionService:
    """Document ingestion orchestration service."""
    
    def __init__(self):
        self.embedding_model = BedrockEmbeddings(
            model_id=settings.bedrock_embedding_model_id,
            region_name=settings.aws_region,
            client=boto3.client('bedrock-runtime', region_name=settings.aws_region)
        )
        self.tokenizer = tiktoken.get_encoding("cl100k_base")
        self.chunker = SentenceSplitter(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap
        )
    
    def _extract_text_from_pdf(self, file_content: bytes) -> tuple[str, int]:
        """Extract text from PDF and return (text, page_count)."""
        try:
            pdf_reader = PdfReader(io.BytesIO(file_content))
            page_count = len(pdf_reader.pages)
            
            text_parts = []
            for page_num, page in enumerate(pdf_reader.pages, start=1):
                text = page.extract_text()
                # Preserve page boundaries with metadata
                text_parts.append(f"[PAGE {page_num}]\n{text}\n")
            
            full_text = "\n".join(text_parts)
            logger.info(f"Extracted {len(full_text)} chars from {page_count} pages")
            return full_text, page_count
        
        except Exception as e:
            logger.error(f"PDF extraction failed: {e}", exc_info=True)
            raise ValueError(f"Failed to extract PDF content: {str(e)}")
    
    def _extract_text_from_docx(self, file_content: bytes) -> tuple[str, int]:
        """Extract text from DOCX and return (text, section_count)."""
        try:
            doc = DocxDocument(io.BytesIO(file_content))
            paragraphs = []
            
            for para in doc.paragraphs:
                if para.text.strip():
                    # Preserve heading styles as section markers
                    if para.style.name.startswith('Heading'):
                        paragraphs.append(f"[SECTION: {para.text}]\n")
                    else:
                        paragraphs.append(para.text)
            
            full_text = "\n".join(paragraphs)
            section_count = len([p for p in paragraphs if p.startswith('[SECTION:')])
            
            logger.info(f"Extracted {len(full_text)} chars with {section_count} sections")
            return full_text, section_count
        
        except Exception as e:
            logger.error(f"DOCX extraction failed: {e}", exc_info=True)
            raise ValueError(f"Failed to extract DOCX content: {str(e)}")
    
    def _extract_text(self, file_content: bytes, mime_type: str) -> tuple[str, Dict[str, int]]:
        """
        Extract text from document based on MIME type.
        
        Returns:
            (text, metadata_dict) where metadata contains page_count or section_count
        """
        if mime_type == 'application/pdf':
            text, count = self._extract_text_from_pdf(file_content)
            return text, {'page_count': count}
        
        elif mime_type in ['application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'application/msword']:
            text, count = self._extract_text_from_docx(file_content)
            return text, {'section_count': count}
        
        elif mime_type.startswith('text/'):
            text = file_content.decode('utf-8')
            return text, {'section_count': 1}
        
        else:
            raise ValueError(f"Unsupported MIME type: {mime_type}")
    
    def _chunk_document(
        self,
        text: str,
        document_id: str,
        filename: str
    ) -> List[DocumentChunk]:
        """
        Chunk document text preserving metadata.
        
        Extracts section headers and page numbers from text markers.
        """
        # Create LlamaIndex document
        llama_doc = LlamaDocument(text=text)
        
        # Chunk with sentence splitter
        nodes = self.chunker.get_nodes_from_documents([llama_doc])
        
        chunks = []
        for idx, node in enumerate(nodes):
            chunk_text = node.get_content()
            
            # Extract metadata from text markers
            section_header = "Unknown"
            page_number = None
            
            # Look for [SECTION: ...] markers
            if '[SECTION:' in chunk_text:
                start = chunk_text.find('[SECTION:') + 9
                end = chunk_text.find(']', start)
                if end > start:
                    section_header = chunk_text[start:end].strip()
            
            # Look for [PAGE n] markers
            if '[PAGE' in chunk_text:
                match = re.search(r'\[PAGE (\d+)\]', chunk_text)
                if match:
                    page_number = int(match.group(1))
            
            # Clean text (remove markers)
            clean_text = chunk_text.replace('[SECTION:', '').replace('[PAGE', '')
            clean_text = re.sub(r'\[\d+\]', '', clean_text).strip()
            
            # Generate chunk ID
            chunk_id = hashlib.sha256(
                f"{document_id}_{idx}_{chunk_text[:50]}".encode()
            ).hexdigest()[:16]
            
            # Count tokens
            token_count = len(self.tokenizer.encode(clean_text))
            
            chunk = DocumentChunk(
                chunk_id=chunk_id,
                chunk_index=idx,
                content=clean_text,
                token_count=token_count,
                metadata={
                    'source_document': filename,
                    'document_id': document_id,
                    'section_header': section_header,
                    'page_number': page_number,
                    'chunk_index': idx
                }
            )
            chunks.append(chunk)
        
        logger.info(f"Created {len(chunks)} chunks from document {filename}")
        return chunks
    
    async def _generate_embeddings(self, chunks: List[DocumentChunk]) -> List[DocumentChunk]:
        """Generate embeddings for all chunks using Bedrock Titan Embed v2."""
        try:
            # Extract texts
            texts = [chunk.content for chunk in chunks]
            
            # Batch embed (Bedrock handles batching internally)
            embeddings = await self.embedding_model.aembed_documents(texts)
            
            # Attach embeddings to chunks
            for chunk, embedding in zip(chunks, embeddings):
                chunk.embedding_vector = embedding
            
            logger.info(f"Generated {len(embeddings)} embeddings")
            return chunks
        
        except Exception as e:
            logger.error(f"Embedding generation failed: {e}", exc_info=True)
            raise
    
    async def ingest_document(
        self,
        file_content: bytes,
        filename: str,
        mime_type: str,
        document_id: str
    ) -> Dict[str, Any]:
        """
        Full ingestion pipeline for a document.
        
        Steps:
        1. Upload to S3
        2. Extract text
        3. Chunk with metadata
        4. Generate embeddings
        5. Index in Neptune (graph + vectors)
        
        Args:
            file_content: Document binary content
            filename: Original filename
            mime_type: MIME type
            document_id: Pre-generated document ID
        
        Returns:
            Ingestion metadata (chunks_created, total_tokens, etc.)
        """
        try:
            logger.info(f"Starting ingestion for {filename} (ID: {document_id})")
            
            # Step 1: Upload to S3
            doc_metadata = await document_service.upload_document(
                document_id=document_id,
                filename=filename,
                file_content=file_content,
                content_type=mime_type
            )

            # Step 2: Extract text
            text, extraction_meta = self._extract_text(file_content, mime_type)
            
            # Step 3: Chunk document
            chunks = self._chunk_document(text, document_id, filename)
            
            # Step 4: Generate embeddings
            chunks = await self._generate_embeddings(chunks)
            
            # Step 5a: Create Document node in Neptune
            await graph_service.add_document_node(
                document_id=document_id,
                metadata={
                    'filename': filename,
                    's3_key': doc_metadata['s3_key'],
                    'mime_type': mime_type,
                    'file_size_bytes': doc_metadata['file_size'],
                    'uploaded_at': datetime.utcnow().isoformat(),
                    **extraction_meta
                }
            )
            
            # Step 5b: Index chunks in Neptune (graph + vectors)
            indexed_count = 0
            total_tokens = 0

            for chunk in chunks:
                chunk_metadata = {
                    **chunk.metadata,
                    "token_count": chunk.token_count
                }

                await graph_service.add_chunk_node(
                    chunk_id=chunk.chunk_id,
                    content=chunk.content,
                    metadata=chunk_metadata,
                    document_id=document_id
                )

                await neptune_vector_service.upsert_chunk_embedding(
                    chunk_id=chunk.chunk_id,
                    embedding=chunk.embedding_vector
                )

                indexed_count += 1
                total_tokens += chunk.token_count

            logger.info(
                f"Ingestion complete: {filename} -> "
                f"{indexed_count} chunks, {total_tokens} tokens"
            )

            return {
                "document_id": document_id,
                "chunks_created": indexed_count,
                "total_tokens": total_tokens,
                "s3_key": doc_metadata["s3_key"],
                **extraction_meta
            }
        
        except Exception as e:
            logger.error(f"Ingestion failed for {filename}: {e}", exc_info=True)
            raise


# Global ingestion service instance
ingestion_service = IngestionService()
