# backend/services/neptune_vector_service.py
"""
Neptune Analytics native vector search service.
Alternative to OpenSearch Serverless using Neptune's built-in vector indexing.
"""

import logging
import json
import re
from typing import List, Dict, Any, Optional

from langchain_aws import BedrockEmbeddings

from backend.config import settings, get_boto3_client

logger = logging.getLogger(__name__)


class NeptuneVectorService:
    """
    Neptune Analytics native vector search service.
    Uses Neptune vector upsert and topK search algorithms.
    """

    def __init__(self):
        self.graph_id = settings.neptune_graph_id
        self.client = get_boto3_client("neptune-graph")
        self.embedding_model = self._create_embedding_model()

    def _create_embedding_model(self) -> BedrockEmbeddings:
        # Cohere models require input_type parameter for queries
        model_kwargs = {}
        if 'cohere' in settings.bedrock_embedding_model_id.lower():
            model_kwargs = {"input_type": "search_query"}
        
        return BedrockEmbeddings(
            model_id=settings.bedrock_embedding_model_id,
            region_name=settings.aws_region,
            client=get_boto3_client("bedrock-runtime"),
            model_kwargs=model_kwargs
        )

    async def search(
        self,
        query: str,
        top_k: int = 10,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        try:
            query_vector = await self.embedding_model.aembed_query(query)

            embedding_str = "[" + ", ".join(str(x) for x in query_vector) + "]"

            if filters:
                filter_parts = ['{equals: {property: "~label", value: "Chunk"}}']
                for key, value in filters.items():
                    if isinstance(value, str):
                        filter_parts.append(f'{{equals: {{property: "{key}", value: "{value}"}}}}')
                    else:
                        filter_parts.append(f'{{equals: {{property: "{key}", value: {value}}}}}')
                vertex_filter_str = "{andAll: [" + ", ".join(filter_parts) + "]}"
            else:
                vertex_filter_str = '{equals: {property: "~label", value: "Chunk"}}'

            cypher_query = f"""
            CALL neptune.algo.vectors.topKByEmbedding(
            {embedding_str},
            {{
                topK: {top_k},
                concurrency: 1
            }}
            )
            YIELD node, score
            WHERE node.`~label` = 'Chunk'
            RETURN node.chunk_id AS chunk_id,
                node.content AS content,
                node.section_header AS section_header,
                node.page_number AS page_number,
                node.chunk_index AS chunk_index,
                node.token_count AS token_count,
                node.source_document AS source_document,
                score
            """
            
            with open("debug_neptune_query.txt", "w", encoding="utf-8") as f:
                f.write(cypher_query)
            response = self.client.execute_query(
                graphIdentifier=self.graph_id,
                queryString=cypher_query,
                language="OPEN_CYPHER",
            )

            payload = response["payload"].read()
            results_data = json.loads(payload)
            results = []

            for row in results_data.get("results", []):
                results.append(
                    {
                        "chunk_id": row.get("chunk_id", ""),
                        "content": row.get("content", ""),
                        "metadata": {
                            "source_document": row.get("source_document", "Unknown"),
                            "section_header": row.get("section_header", "N/A"),
                            "page_number": row.get("page_number"),
                            "chunk_index": row.get("chunk_index", 0),
                            "token_count": row.get("token_count", 0),
                        },
                        "score": row.get("score", 0.0),
                    }
                )

            logger.info(f"Neptune vector search returned {len(results)} results")

            # Temporary safety net: if vector search returns no results but chunks exist
            # in the graph, fall back to a simple lexical search so that grounded
            # sources can still be attached while vector indexing is being debugged.
            if not results:
                logger.warning(
                    "Neptune vector search returned 0 results; falling back to lexical search"
                )

                # Basic keyword-based, case-insensitive search across Chunk nodes.
                # Extract a few informative tokens from the query instead of using the
                # entire string as a substring, which rarely matches.
                tokens = [
                    t.lower()
                    for t in re.split(r"\W+", query)
                    if len(t) >= 4
                ]

                # Limit to a small number of distinct keywords
                keywords: List[str] = []
                seen = set()
                for t in tokens:
                    if t not in seen:
                        seen.add(t)
                        keywords.append(t)
                    if len(keywords) >= 5:
                        break

                if not keywords:
                    # Fall back to the whole query lowercased as a single keyword
                    keywords = [query.lower()]

                where_clauses = []
                params: Dict[str, Any] = {}
                for idx, kw in enumerate(keywords):
                    param_name = f"kw{idx}"
                    where_clauses.append(
                        f"toLower(c.content) CONTAINS ${param_name}"
                    )
                    params[param_name] = kw

                where_expr = " OR ".join(where_clauses)

                fallback_query = f"""
                MATCH (d:Document)-[:CONTAINS]->(c:Chunk)
                WHERE {where_expr}
                RETURN c.chunk_id AS chunk_id,
                       c.content AS content,
                       c.section_header AS section_header,
                       c.page_number AS page_number,
                       c.chunk_index AS chunk_index,
                       c.token_count AS token_count,
                       d.filename AS source_document,
                       0.0 AS score
                LIMIT {top_k}
                """

                try:
                    fb_response = self.client.execute_query(
                        graphIdentifier=self.graph_id,
                        queryString=fallback_query,
                        language="OPEN_CYPHER",
                        parameters=params,
                    )

                    fb_payload = fb_response["payload"].read()
                    fb_results_data = json.loads(fb_payload)

                    for row in fb_results_data.get("results", []):
                        results.append(
                            {
                                "chunk_id": row.get("chunk_id", ""),
                                "content": row.get("content", ""),
                                "metadata": {
                                    "source_document": row.get("source_document", "Unknown"),
                                    "section_header": row.get("section_header", "N/A"),
                                    "page_number": row.get("page_number"),
                                    "chunk_index": row.get("chunk_index", 0),
                                    "token_count": row.get("token_count", 0),
                                },
                                "score": row.get("score", 0.0),
                            }
                        )

                    logger.info(
                        "Neptune lexical fallback search returned %d results", len(results)
                    )
                except Exception as fb_err:
                    logger.error(
                        f"Neptune lexical fallback search error: {fb_err}", exc_info=True
                    )

            return results

        except Exception as e:
            logger.error(f"Neptune vector search error: {e}", exc_info=True)
            raise

    async def upsert_chunk_embedding(
        self,
        chunk_id: str,
        embedding: List[float],
    ) -> bool:
        """
        Upsert a single embedding for an existing Chunk node.
        """
        try:
            cypher_query = """
            MATCH (c:Chunk {chunk_id: $chunk_id})
            WITH c, $embedding AS input_embedding
            CALL neptune.algo.vectors.upsert(c, input_embedding)
            YIELD success
            RETURN c.chunk_id AS chunk_id, success
            """

            response = self.client.execute_query(
                graphIdentifier=self.graph_id,
                queryString=cypher_query,
                language="OPEN_CYPHER",
                parameters={
                    "chunk_id": chunk_id,
                    "embedding": embedding,
                },
            )

            payload = response["payload"].read()
            results_data = json.loads(payload)
            success = bool(results_data.get("results", [{}])[0].get("success", False))

            if success:
                logger.debug(f"Upserted vector for chunk {chunk_id}")
            else:
                logger.warning(f"Vector upsert reported unsuccessful for chunk {chunk_id}")

            return success

        except Exception as e:
            logger.error(f"Neptune vector upsert error for chunk {chunk_id}: {e}", exc_info=True)
            raise

    async def index_chunks(
        self,
        chunks: List[Dict[str, Any]],
    ) -> int:
        """
        Upsert embeddings for multiple existing Chunk nodes.

        Each chunk dict must contain:
        - chunk_id
        - embedding
        """
        try:
            indexed_count = 0

            for chunk in chunks:
                success = await self.upsert_chunk_embedding(
                    chunk_id=chunk["chunk_id"],
                    embedding=chunk["embedding"],
                )
                if success:
                    indexed_count += 1

            logger.info(f"Indexed vectors for {indexed_count} chunks in Neptune")
            return indexed_count

        except Exception as e:
            logger.error(f"Neptune indexing error: {e}", exc_info=True)
            raise

    async def delete_by_document(self, document_id: str) -> int:
        """
        Delete all Chunk nodes for a document.

        Assumes Chunk nodes store source_document or document_id as a scalar property.
        """
        try:
            cypher_query = """
            MATCH (c:Chunk)
            WHERE c.document_id = $document_id OR c.source_document = $document_id
            DETACH DELETE c
            RETURN count(c) AS deleted_count
            """

            response = self.client.execute_query(
                graphIdentifier=self.graph_id,
                queryString=cypher_query,
                language="OPEN_CYPHER",
                parameters={"document_id": document_id},
            )

            payload = response["payload"].read()
            results = json.loads(payload)
            deleted = results.get("results", [{}])[0].get("deleted_count", 0)

            logger.info(f"Deleted {deleted} chunks for document {document_id}")
            return deleted

        except Exception as e:
            logger.error(f"Neptune deletion error: {e}", exc_info=True)
            raise


neptune_vector_service = NeptuneVectorService()
