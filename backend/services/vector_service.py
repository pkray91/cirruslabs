# backend/services/vector_service.py
"""
OpenSearch Serverless vector search service.
Handles kNN semantic search across document embeddings.
"""

import logging
from typing import List, Dict, Any, Optional

from opensearchpy import AsyncOpenSearch, RequestsHttpConnection
from langchain_aws import BedrockEmbeddings

from backend.config import settings, get_boto3_client


logger = logging.getLogger(__name__)


class VectorService:
    """OpenSearch Serverless vector search service."""
    
    def __init__(self):
        self.endpoint = settings.opensearch_endpoint
        self.index_name = settings.opensearch_index_name
        self.embedding_model = self._create_embedding_model()
        self._client = None
    
    def _create_embedding_model(self) -> BedrockEmbeddings:
        """Create Bedrock embeddings model (Titan Text Embed v2)."""
        # Cohere models require input_type parameter for queries
        model_kwargs = {}
        if 'cohere' in settings.bedrock_embedding_model_id.lower():
            model_kwargs = {"input_type": "search_query"}
        
        return BedrockEmbeddings(
            model_id=settings.bedrock_embedding_model_id,
            region_name=settings.aws_region,
            client=get_boto3_client('bedrock-runtime'),
            model_kwargs=model_kwargs
        )
    
    def get_client(self) -> AsyncOpenSearch:
        """Get or create OpenSearch client."""
        if self._client is None:
            # OpenSearch Serverless uses AWS SigV4 auth
            from opensearchpy import AWSV4SignerAuth
            
            credentials = boto3.Session().get_credentials()
            auth = AWSV4SignerAuth(credentials, settings.aws_region, 'aoss')
            
            self._client = AsyncOpenSearch(
                hosts=[{'host': self.endpoint.replace('https://', ''), 'port': 443}],
                http_auth=auth,
                use_ssl=True,
                verify_certs=True,
                connection_class=RequestsHttpConnection,
                pool_maxsize=20
            )
            
            logger.info(f"Connected to OpenSearch Serverless: {self.endpoint}")
        
        return self._client
    
    async def search(
        self,
        query: str,
        top_k: int = 10,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Semantic vector search.
        
        Args:
            query: Natural language search query
            top_k: Number of results to return
            filters: Optional metadata filters
        
        Returns:
            List of search results with content, metadata, and scores
        """
        try:
            # Generate query embedding
            query_vector = await self.embedding_model.aembed_query(query)
            
            # Build kNN search query
            search_body = {
                "size": top_k,
                "query": {
                    "knn": {
                        "embedding": {
                            "vector": query_vector,
                            "k": top_k
                        }
                    }
                }
            }
            
            # Add metadata filters if provided
            if filters:
                search_body["query"] = {
                    "bool": {
                        "must": [
                            {"knn": search_body["query"]["knn"]},
                            {"term": filters}
                        ]
                    }
                }
            
            # Execute search
            client = self.get_client()
            response = await client.search(
                index=self.index_name,
                body=search_body
            )
            
            # Parse results
            results = []
            for hit in response['hits']['hits']:
                results.append({
                    "chunk_id": hit['_id'],
                    "content": hit['_source'].get('content', ''),
                    "metadata": hit['_source'].get('metadata', {}),
                    "score": hit['_score']
                })
            
            logger.info(f"Vector search returned {len(results)} results")
            return results
        
        except Exception as e:
            logger.error(f"Vector search error: {e}", exc_info=True)
            raise
    
    async def index_chunks(
        self,
        chunks: List[Dict[str, Any]]
    ) -> int:
        """
        Index document chunks with embeddings.
        
        Args:
            chunks: List of chunks with content and metadata
        
        Returns:
            Number of chunks indexed
        """
        # TODO: Implement in Phase 3
        logger.warning("index_chunks not yet implemented - Phase 3")
        return 0
    
    async def delete_by_document(self, document_id: str) -> int:
        """Delete all chunks for a document."""
        # TODO: Implement in Phase 3
        logger.warning("delete_by_document not yet implemented - Phase 3")
        return 0
    
    async def close(self):
        """Close OpenSearch client."""
        if self._client:
            await self._client.close()


# Global vector service instance
vector_service = VectorService()
