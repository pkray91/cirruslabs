"""
Diagnostics endpoints for Neptune graph and vector search.
Provides summary stats and a vector self-query sanity test.
"""

import logging
import json
from typing import Optional

import boto3
from fastapi import APIRouter, HTTPException
import httpx

from backend.config import settings
from backend.services.neptune_vector_service import neptune_vector_service


logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/neptune/summary")
async def neptune_summary():
    """Return high-level Neptune Document/Chunk counts and a small sample."""
    try:
        client = boto3.client("neptune-graph", region_name=settings.aws_region)

        # Overall counts
        count_query = """
        MATCH (d:Document)-[:CONTAINS]->(c:Chunk)
        RETURN count(d) AS doc_count, count(c) AS chunk_count
        """
        count_resp = client.execute_query(
            graphIdentifier=settings.neptune_graph_id,
            queryString=count_query,
            language="OPEN_CYPHER",
        )
        count_results = json.loads(count_resp["payload"].read()).get("results", [])
        counts = count_results[0] if count_results else {"doc_count": 0, "chunk_count": 0}

        # Sample documents and chunk counts
        sample_query = """
        MATCH (d:Document)
        OPTIONAL MATCH (d)-[:CONTAINS]->(c:Chunk)
        WITH d, count(c) AS chunk_count
        RETURN d.document_id AS document_id,
               d.filename AS filename,
               d.uploaded_at AS uploaded_at,
               chunk_count
        ORDER BY d.uploaded_at DESC
        LIMIT 5
        """
        sample_resp = client.execute_query(
            graphIdentifier=settings.neptune_graph_id,
            queryString=sample_query,
            language="OPEN_CYPHER",
        )
        sample_results = json.loads(sample_resp["payload"].read()).get("results", [])

        return {
            "graph_id": settings.neptune_graph_id,
            "region": settings.aws_region,
            "doc_count": counts.get("doc_count", 0),
            "chunk_count": counts.get("chunk_count", 0),
            "sample_documents": sample_results,
        }

    except Exception as e:
        logger.error(f"Neptune summary diagnostics failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Neptune summary error: {str(e)}")


@router.get("/neptune/vector-self-test")
async def neptune_vector_self_test(document_id: Optional[str] = None):
    """Run a vector search using an existing chunk's content as the query.

    This validates that:
    - Chunk nodes exist in the active graph
    - Embeddings were upserted
    - topKByEmbedding returns non-zero candidates
    """
    try:
        client = boto3.client("neptune-graph", region_name=settings.aws_region)

        if document_id:
            chunk_query = """
            MATCH (d:Document {document_id: $document_id})-[:CONTAINS]->(c:Chunk)
            RETURN d.document_id AS document_id,
                   d.filename AS filename,
                   c.chunk_id AS chunk_id,
                   c.chunk_index AS chunk_index,
                   c.content AS content
            LIMIT 1
            """
            params = {"document_id": document_id}
        else:
            chunk_query = """
            MATCH (d:Document)-[:CONTAINS]->(c:Chunk)
            RETURN d.document_id AS document_id,
                   d.filename AS filename,
                   c.chunk_id AS chunk_id,
                   c.chunk_index AS chunk_index,
                   c.content AS content
            LIMIT 1
            """
            params = {}

        chunk_resp = client.execute_query(
            graphIdentifier=settings.neptune_graph_id,
            queryString=chunk_query,
            language="OPEN_CYPHER",
            parameters=params,
        )
        chunk_results = json.loads(chunk_resp["payload"].read()).get("results", [])

        if not chunk_results:
            raise HTTPException(status_code=404, detail="No Chunk nodes found in Neptune graph")

        sample = chunk_results[0]
        query_text = sample.get("content", "")

        if not query_text:
            raise HTTPException(status_code=500, detail="Sample chunk has empty content")

        # Run vector search using the chunk's own content
        search_results = await neptune_vector_service.search(query_text, top_k=5)

        return {
            "graph_id": settings.neptune_graph_id,
            "region": settings.aws_region,
            "sample_chunk": {
                "document_id": sample.get("document_id"),
                "filename": sample.get("filename"),
                "chunk_id": sample.get("chunk_id"),
                "chunk_index": sample.get("chunk_index"),
            },
            "query_preview": query_text[:256],
            "result_count": len(search_results),
            "top_results": search_results[:5],
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Neptune vector self-test failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Neptune vector self-test error: {str(e)}")


@router.get("/mcp/health")
async def mcp_health_check():
    """Check MCP server reachability and health from the backend.

    This verifies that settings.mcp_server_url is reachable and that the MCP
    FastAPI app responds on /health. Use this to debug "All connection attempts
    failed" errors from graph_traverse and cypher_query tools.
    """
    url = f"{settings.mcp_server_url}/health"

    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(url)
        return {
            "reachable": True,
            "status_code": resp.status_code,
            "url": url,
            "body": resp.json() if resp.headers.get("content-type", "").startswith("application/json") else resp.text,
        }
    except Exception as e:
        logger.error(f"MCP health check failed: {e}", exc_info=True)
        return {
            "reachable": False,
            "url": url,
            "error": str(e),
        }
