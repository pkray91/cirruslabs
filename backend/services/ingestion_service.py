# backend/services/ingestion_service.py
"""
Document ingestion pipeline.
Orchestrates: upload → chunk → embed → index (Neptune graph + vectors).
"""

import logging
import os
import json
import asyncio
from typing import List, Dict, Any, BinaryIO
from datetime import datetime
from backend.services.neptune_vector_service import neptune_vector_service

import hashlib
import io
import re
import boto3

from langchain_aws import BedrockEmbeddings
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core import Document as LlamaDocument
import tiktoken

# Document parsers
from pypdf import PdfReader
from docx import Document as DocxDocument

from backend.config import settings, get_boto3_client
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
logger.warning("INGESTION_SERVICE VERSION MARKER: boto3 import present - 2026-03-26 13:01")

def embed_texts_titan_v2(texts):
    """
    Direct Bedrock call for Amazon Titan Embed v2 model.
    Bypasses LangChain wrapper to use validated request shape.
    
    Args:
        texts: List of text strings to embed
        
    Returns:
        List of embedding vectors (floats)
    """
    session = boto3.Session()
    bedrock_runtime = session.client(
        "bedrock-runtime",
        region_name=settings.aws_region,
        aws_access_key_id=settings.aws_access_key_id if settings.aws_access_key_id else None,
        aws_secret_access_key=settings.aws_secret_access_key if settings.aws_secret_access_key else None
    )

    vectors = []
    for text in texts:
        body = {"inputText": text}

        resp = bedrock_runtime.invoke_model(
            modelId=settings.bedrock_embedding_model_id,
            body=json.dumps(body),
            contentType="application/json",
            accept="application/json",
        )

        raw = json.loads(resp["body"].read())
        vectors.append(raw["embedding"])

    return vectors
# def embed_texts_cohere_v3(texts):
#     session = boto3.Session()
#     sts = session.client("sts", region_name="us-east-1")
#     ident = sts.get_caller_identity()

#     logger.warning("embed helper AWS_PROFILE=%s", os.getenv("AWS_PROFILE"))
#     logger.warning("embed helper AWS_DEFAULT_REGION=%s", os.getenv("AWS_DEFAULT_REGION"))
#     logger.warning("embed helper caller identity=%s", ident)

#     bedrock_runtime = session.client("bedrock-runtime", region_name="us-east-1")

#     body = {
#         "texts": texts,
#         "input_type": "search_document",
#         "embedding_types": ["float"]
#     }

#     resp = bedrock_runtime.invoke_model(
#         modelId="cohere.embed-english-v3",
#         body=json.dumps(body),
#         contentType="application/json",
#         accept="application/json",
#     )

#     raw = json.loads(resp["body"].read())
#     return raw["embeddings"]["float"]


class IngestionService:
    """Document ingestion orchestration service."""
    
    def __init__(self):
        # Runtime logging for embedding model configuration
        logger.warning("ENV BEDROCK_EMBEDDING_MODEL_ID=%s", os.getenv("BEDROCK_EMBEDDING_MODEL_ID"))
        logger.warning("Embedding model configured: %s", settings.bedrock_embedding_model_id)
        
        # Note: Using direct Bedrock API call (embed_texts_titan_v2) instead of LangChain wrapper
        # Keeping BedrockEmbeddings instance for compatibility but not used in production
        self.embedding_model = BedrockEmbeddings(
            model_id=settings.bedrock_embedding_model_id,
            region_name=settings.aws_region,
            client=get_boto3_client('bedrock-runtime')
        )
        logger.warning("Embedding model object: %s", getattr(self.embedding_model, "model_id", None))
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
                
                # Detect section headings in PDF text
                # Look for lines that are all caps, short (< 50 chars), or numbered sections
                processed_lines = []
                for line in text.split('\n'):
                    line_stripped = line.strip()
                    if line_stripped:
                        # Detect potential section headings:
                        # - All uppercase and < 50 chars
                        # - Starts with number followed by period/colon (e.g., "1. Introduction")
                        # - Appears bold-like (isolated short line)
                        is_heading = (
                            (line_stripped.isupper() and len(line_stripped) < 50 and len(line_stripped) > 2) or
                            (re.match(r'^\d+\.\s+[A-Z]', line_stripped)) or
                            (re.match(r'^[A-Z][a-z]+.*:$', line_stripped) and len(line_stripped) < 50)
                        )
                        
                        if is_heading:
                            processed_lines.append(f"[SECTION: {line_stripped}]")
                        else:
                            processed_lines.append(line)
                    else:
                        processed_lines.append(line)
                
                processed_text = '\n'.join(processed_lines)
                # Preserve page boundaries with metadata
                text_parts.append(f"[PAGE {page_num}]\n{processed_text}\n")
            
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
        Chunk document text preserving metadata with contextual enrichment.
        
        Extracts section headers and page numbers from text markers.
        Carries forward section context across chunks for better retrieval.
        """
        # Create LlamaIndex document
        llama_doc = LlamaDocument(text=text)
        
        # Chunk with sentence splitter
        nodes = self.chunker.get_nodes_from_documents([llama_doc])
        
        # Track current section and page across chunks for context preservation
        current_section = "Unknown"
        current_page = None
        
        chunks = []
        for idx, node in enumerate(nodes):
            chunk_text = node.get_content()
            
            # Update section tracking if new section marker found
            if '[SECTION:' in chunk_text:
                # Find ALL section markers in chunk (might have multiple)
                section_matches = re.findall(r'\[SECTION: ([^\]]+)\]', chunk_text)
                if section_matches:
                    # Use the last section marker found in chunk
                    current_section = section_matches[-1].strip()
            
            # Update page tracking if new page marker found
            if '[PAGE' in chunk_text:
                page_matches = re.findall(r'\[PAGE (\d+)\]', chunk_text)
                if page_matches:
                    # Use the last page marker found in chunk
                    current_page = int(page_matches[-1])
            
            # Clean text (remove markers)
            clean_text = re.sub(r'\[SECTION: [^\]]+\]', '', chunk_text)
            clean_text = re.sub(r'\[PAGE \d+\]', '', clean_text)
            clean_text = clean_text.strip()
            
            # Skip empty chunks
            if not clean_text or len(clean_text) < 10:
                continue
            
            # Add contextual header to chunk for better retrieval
            # This helps the model understand where this information came from
            doc_name = filename.replace('.pdf', '').replace('.docx', '').replace('-', ' ')
            context_header = f"Document: {doc_name}"
            if current_section and current_section != "Unknown":
                context_header += f" | Section: {current_section}"
            if current_page:
                context_header += f" | Page: {current_page}"
            
            # Prepend context to chunk content for embedding
            enriched_content = f"{context_header}\n\n{clean_text}"
            
            # Generate chunk ID
            chunk_id = hashlib.sha256(
                f"{document_id}_{idx}_{clean_text[:50]}".encode()
            ).hexdigest()[:16]
            
            # Count tokens (on enriched content as that's what gets embedded)
            token_count = len(self.tokenizer.encode(enriched_content))
            
            chunk = DocumentChunk(
                chunk_id=chunk_id,
                chunk_index=idx,
                content=enriched_content,  # Store enriched content with context
                token_count=token_count,
                metadata={
                    'source_document': filename,
                    'document_id': document_id,
                    'section_header': current_section,  # Use tracked section
                    'page_number': current_page,  # Use tracked page
                    'chunk_index': idx,
                    'original_content': clean_text  # Store original without context header
                }
            )
            chunks.append(chunk)
        
        logger.info(f"Created {len(chunks)} chunks from document {filename}")
        return chunks
    
    async def _generate_embeddings(
        self, 
        chunks: List[DocumentChunk],
        batch_size: int = 10
    ) -> List[DocumentChunk]:
        """
        Generate embeddings for all chunks using Bedrock Titan Embed v2.
        
        Processes chunks in batches to avoid overwhelming the connection pool
        and reduce timeout risks from excessive concurrent requests.
        
        Args:
            chunks: List of document chunks to embed
            batch_size: Number of chunks to process concurrently (default: 10)
        
        Returns:
            Chunks with embedding_vector populated
        """
        try:
            total_chunks = len(chunks)
            logger.warning("_generate_embeddings starting with model: %s", getattr(self.embedding_model, "model_id", None))
            logger.info(f"Generating embeddings for {total_chunks} chunks in batches of {batch_size}")
            
            # Process chunks in batches to limit concurrent API calls
            for i in range(0, total_chunks, batch_size):
                batch = chunks[i:i + batch_size]
                texts = [chunk.content for chunk in batch]
                
                # Embed current batch - using direct Bedrock call to bypass LangChain wrapper
                embeddings = await asyncio.to_thread(embed_texts_titan_v2, texts)
                
                # Attach embeddings to chunks
                for chunk, embedding in zip(batch, embeddings):
                    chunk.embedding_vector = embedding
                
                logger.info(f"Processed batch {i // batch_size + 1}/{(total_chunks + batch_size - 1) // batch_size} ({len(batch)} chunks)")
            
            logger.info(f"Successfully generated {total_chunks} embeddings")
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
                    'checksum': doc_metadata['checksum'],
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
