# backend/services/graph_service.py
"""
Neptune Analytics graph operations service.
Handles graph mutations, entity creation, and relationship management.
"""
import logging
from typing import List, Dict, Any, Optional
import json

from gremlin_python.driver import client, serializer
from gremlin_python.driver.protocol import GremlinServerError

from backend.config import settings, get_boto3_client


logger = logging.getLogger(__name__)


class GraphService:
    """Neptune Analytics graph operations service."""
    
    def __init__(self):
        self.graph_id = settings.neptune_graph_id
        self.endpoint = settings.neptune_graph_endpoint
        self.neptune_client = get_boto3_client('neptune-graph')
        self._gremlin_client = None
    
    def get_gremlin_client(self):
        """Get or create Gremlin client connection."""
        if self._gremlin_client is None:
            try:
                self._gremlin_client = client.Client(
                    url=f"wss://{self.endpoint}:8182/gremlin",
                    traversal_source="g",
                    message_serializer=serializer.GraphSONSerializersV3d0()
                )
                logger.info(f"Connected to Neptune Analytics via Gremlin: {self.graph_id}")
            except Exception as e:
                logger.error(f"Failed to connect to Neptune: {e}", exc_info=True)
                raise
        return self._gremlin_client
    
    async def add_document_node(
        self,
        document_id: str,
        metadata: Dict[str, Any]
    ) -> str:
        try:
            cypher_query = """
            CREATE (d:Document {
                document_id: $document_id,
                filename: $filename,
                checksum: $checksum,
                s3_key: $s3_key,
                mime_type: $mime_type,
                file_size: $file_size,
                uploaded_at: datetime()
            })
            RETURN d.document_id
            """

            self.neptune_client.execute_query(
                graphIdentifier=self.graph_id,
                queryString=cypher_query,
                language='OPEN_CYPHER',
                parameters={
                    'document_id': document_id,
                    'filename': metadata.get('filename', ''),
                    'checksum': metadata.get('checksum', ''),
                    's3_key': metadata.get('s3_key', ''),
                    'mime_type': metadata.get('mime_type', ''),
                    'file_size': metadata.get('file_size_bytes', 0),
                }
            )

            logger.info(f"Document node created: {document_id}")
            return document_id

        except Exception as e:
            logger.error(f"Failed to create document node: {e}", exc_info=True)
            raise

    
    async def add_chunk_node(
        self,
        chunk_id: str,
        content: str,
        metadata: Dict[str, Any],
        document_id: str
    ) -> str:
        """
        Add a Chunk node to the graph with embedding vector.
        
        Args:
            chunk_id: Unique chunk identifier
            content: Chunk text content
            metadata: Chunk metadata (section, page, etc.)
            document_id: Parent document ID
        
        Returns:
            Chunk node ID
        """
        try:
            cypher_query = """
            MATCH (d:Document {document_id: $document_id})
            CREATE (c:Chunk {
                chunk_id: $chunk_id,
                content: $content,
                chunk_index: $chunk_index,
                section_header: $section_header,
                page_number: $page_number,
                token_count: $token_count,
                created_at: datetime()
            })
            CREATE (d)-[:CONTAINS]->(c)
            RETURN c.chunk_id
            """
            
            response = self.neptune_client.execute_query(
                graphIdentifier=self.graph_id,
                queryString=cypher_query,
                language='OPEN_CYPHER',
                parameters={
                    'document_id': document_id,
                    'chunk_id': chunk_id,
                    'content': content,
                    'chunk_index': metadata.get('chunk_index', 0),
                    'section_header': metadata.get('section_header', ''),
                    'page_number': metadata.get('page_number', 0),
                    'token_count': metadata.get('token_count', 0)
                }
            )
            
            logger.debug(f"Chunk node created: {chunk_id}")
            return chunk_id
        
        except Exception as e:
            logger.error(f"Failed to create chunk node: {e}", exc_info=True)
            raise
    
    async def delete_document_graph(self, document_id: str) -> int:
        """
        Delete document and all associated chunks from graph.
        
        Args:
            document_id: Document to delete
        
        Returns:
            Number of nodes deleted
        """
        try:
            cypher_query = """
            MATCH (d:Document {document_id: $document_id})
            OPTIONAL MATCH (d)-[:CONTAINS]->(c:Chunk)
            DETACH DELETE d, c
            RETURN count(d) + count(c) AS deleted_count
            """
            
            response = self.neptune_client.execute_query(
                graphIdentifier=self.graph_id,
                queryString=cypher_query,
                language='OPEN_CYPHER',
                parameters={'document_id': document_id}
            )
            
            results = json.loads(response['payload'].read())
            deleted = results.get('results', [{}])[0].get('deleted_count', 0)
            
            logger.info(f"Deleted {deleted} nodes for document {document_id}")
            return deleted
        
        except Exception as e:
            logger.error(f"Failed to delete document graph: {e}", exc_info=True)
            raise
    
    async def get_document_chunk_count(self, document_id: str) -> int:
        """Get number of chunks for a document."""
        try:
            cypher_query = """
            MATCH (d:Document {document_id: $document_id})-[:CONTAINS]->(c:Chunk)
            RETURN count(c) AS chunk_count
            """
            
            response = self.neptune_client.execute_query(
                graphIdentifier=self.graph_id,
                queryString=cypher_query,
                language='OPEN_CYPHER',
                parameters={'document_id': document_id}
            )
            
            results = json.loads(response['payload'].read())
            return results.get('results', [{}])[0].get('chunk_count', 0)
        
        except Exception as e:
            logger.error(f"Failed to get chunk count: {e}", exc_info=True)
            return 0
    
    async def find_document_by_checksum(self, checksum: str) -> Optional[Dict[str, Any]]:
        """Check if document with this checksum already exists."""
        try:
            cypher_query = """
            MATCH (d:Document {checksum: $checksum})
            OPTIONAL MATCH (d)-[:CONTAINS]->(c:Chunk)
            WITH d, count(c) AS chunk_count
            RETURN d.document_id AS document_id, 
                   d.filename AS filename, 
                   d.uploaded_at AS uploaded_at, 
                   chunk_count
            LIMIT 1
            """
            
            response = self.neptune_client.execute_query(
                graphIdentifier=self.graph_id,
                queryString=cypher_query,
                language='OPEN_CYPHER',
                parameters={'checksum': checksum}
            )
            
            results = json.loads(response['payload'].read()).get('results', [])
            if results:
                return results[0]
            return None
        
        except Exception as e:
            logger.error(f"Failed to check for duplicate document: {e}", exc_info=True)
            return None
    
    async def get_graph_summary(self) -> Dict[str, Any]:
        """
        Get summary statistics for the graph database.
        
        Returns:
            Dictionary with document_count, chunk_count, and other metrics
        """
        try:
            cypher_query = """
            MATCH (d:Document)
            OPTIONAL MATCH (d)-[:CONTAINS]->(c:Chunk)
            RETURN count(DISTINCT d) AS document_count,
                   count(c) AS chunk_count
            """
            
            response = self.neptune_client.execute_query(
                graphIdentifier=self.graph_id,
                queryString=cypher_query,
                language='OPEN_CYPHER',
                parameters={}
            )
            
            results = json.loads(response['payload'].read()).get('results', [])
            if results:
                result = results[0]
                return {
                    'document_count': result.get('document_count', 0),
                    'chunk_count': result.get('chunk_count', 0)
                }
            
            return {'document_count': 0, 'chunk_count': 0}
        
        except Exception as e:
            logger.error(f"Failed to get graph summary: {e}", exc_info=True)
            return {'document_count': 0, 'chunk_count': 0}
    
    def close(self):
        """Close Gremlin client connection."""
        if self._gremlin_client:
            self._gremlin_client.close()
            self._gremlin_client = None


# Global graph service instance
graph_service = GraphService()
