# backend/mcp_server.py
"""
MCP (Model Context Protocol) Server for Neptune Analytics Graph Access.
Provides graph traversal and Cypher query execution as tools for the agent.
"""

import logging
import json
from typing import Dict, Any, List, Optional
from datetime import datetime

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
import uvicorn
from gremlin_python.driver import client, serializer
from gremlin_python.driver.protocol import GremlinServerError

from backend.config import settings, setup_logging


logger = setup_logging()


# Pydantic models for MCP tool requests/responses
class GraphTraversalRequest(BaseModel):
    """Request to traverse the Neptune graph."""
    entity_id: str = Field(..., description="Starting entity ID")
    relationship_type: Optional[str] = Field(None, description="Filter by relationship type")
    max_depth: int = Field(default=2, ge=1, le=4, description="Maximum traversal depth")
    limit: int = Field(default=20, ge=1, le=100, description="Maximum results to return")


class CypherQueryRequest(BaseModel):
    """Request to execute a Cypher query on Neptune."""
    query: str = Field(..., description="OpenCypher query to execute")
    parameters: Optional[Dict[str, Any]] = Field(default=None, description="Query parameters")


class GraphNode(BaseModel):
    """Graph node representation."""
    id: str
    label: str
    properties: Dict[str, Any]


class GraphRelationship(BaseModel):
    """Graph relationship representation."""
    id: str
    type: str
    source_id: str
    target_id: str
    properties: Dict[str, Any]


class GraphTraversalResponse(BaseModel):
    """Response from graph traversal."""
    nodes: List[GraphNode]
    relationships: List[GraphRelationship]
    traversal_depth: int
    total_nodes: int
    total_relationships: int


class CypherQueryResponse(BaseModel):
    """Response from Cypher query execution."""
    results: List[Dict[str, Any]]
    row_count: int
    execution_time_ms: float


# Neptune Analytics client
class NeptuneClient:
    """Client for Neptune Analytics graph database."""
    
    def __init__(self):
        self.endpoint = settings.neptune_graph_endpoint
        self.graph_id = settings.neptune_graph_id
        self._client = None
    
    def get_client(self):
        """Get or create Gremlin client connection."""
        if self._client is None:
            try:
                # Neptune Analytics uses WebSocket connection
                self._client = client.Client(
                    url=f"wss://{self.endpoint}:8182/gremlin",
                    traversal_source="g",
                    message_serializer=serializer.GraphSONSerializersV3d0()
                )
                logger.info(f"Connected to Neptune Analytics: {self.graph_id}")
            except Exception as e:
                logger.error(f"Failed to connect to Neptune: {e}", exc_info=True)
                raise HTTPException(
                    status_code=503,
                    detail=f"Neptune Analytics connection failed: {str(e)}"
                )
        return self._client
    
    async def execute_gremlin(self, query: str) -> List[Dict[str, Any]]:
        """Execute a Gremlin query."""
        try:
            client_conn = self.get_client()
            result_set = client_conn.submit(query)
            results = []
            
            for result in result_set:
                # Convert Gremlin results to dict
                if hasattr(result, 'properties'):
                    # Vertex
                    results.append({
                        "id": str(result.id),
                        "label": result.label,
                        "properties": {k: v[0].value if isinstance(v, list) else v 
                                      for k, v in result.properties.items()}
                    })
                elif hasattr(result, 'inV'):
                    # Edge
                    results.append({
                        "id": str(result.id),
                        "label": result.label,
                        "outV": str(result.outV),
                        "inV": str(result.inV),
                        "properties": dict(result.properties) if hasattr(result, 'properties') else {}
                    })
                else:
                    results.append(result)
            
            return results
        
        except GremlinServerError as e:
            logger.error(f"Gremlin query error: {e}", exc_info=True)
            raise HTTPException(status_code=400, detail=f"Gremlin query failed: {str(e)}")
        except Exception as e:
            logger.error(f"Neptune query execution failed: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"Query execution error: {str(e)}")
    
    async def execute_cypher(self, query: str, parameters: Optional[Dict] = None) -> List[Dict[str, Any]]:
        """Execute an OpenCypher query on Neptune Analytics."""
        try:
            # Neptune Analytics supports OpenCypher via the ExecuteQuery API
            # For now, we'll use Gremlin; full Cypher support requires boto3 neptune-graph client
            logger.warning("OpenCypher execution via boto3 not yet implemented, using Gremlin translation")
            
            # This is a placeholder - implement with boto3 neptune-graph client for production
            import boto3
            neptune_client = boto3.client('neptune-graph', region_name=settings.aws_region)
            
            response = neptune_client.execute_query(
                graphIdentifier=self.graph_id,
                queryString=query,
                language='OPEN_CYPHER',
                parameters=parameters or {}
            )
            
            return json.loads(response['payload'].read())['results']
        
        except Exception as e:
            logger.error(f"Cypher query execution failed: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"Cypher query error: {str(e)}")
    
    def close(self):
        """Close Neptune client connection."""
        if self._client:
            self._client.close()
            self._client = None


# FastAPI MCP Server
app = FastAPI(
    title="Neptune Analytics MCP Server",
    description="Model Context Protocol server for graph traversal and Cypher queries",
    version="1.0.0"
)

neptune_client = NeptuneClient()


@app.on_event("shutdown")
async def shutdown_event():
    """Clean up Neptune connections on shutdown."""
    neptune_client.close()
    logger.info("MCP server shutdown complete")


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "graph_id": settings.neptune_graph_id,
        "timestamp": datetime.utcnow().isoformat()
    }


@app.post("/tools/graph/traverse", response_model=GraphTraversalResponse)
async def traverse_graph(request: GraphTraversalRequest):
    """
    MCP Tool: Traverse the knowledge graph from a starting entity.
    
    Returns connected nodes and relationships up to max_depth hops.
    """
    start_time = datetime.utcnow()
    
    logger.info(
        f"Graph traversal requested",
        extra={
            "entity_id": request.entity_id,
            "max_depth": request.max_depth,
            "relationship_type": request.relationship_type
        }
    )
    
    try:
        # Build Gremlin traversal query
        edge_filter = f".hasLabel('{request.relationship_type}')" if request.relationship_type else ""
        
        gremlin_query = f"""
        g.V('{request.entity_id}')
          .repeat(bothE(){edge_filter}.otherV().simplePath())
          .times({request.max_depth})
          .emit()
          .limit({request.limit})
          .dedup()
          .path()
          .by(elementMap())
        """
        
        results = await neptune_client.execute_gremlin(gremlin_query)
        
        # Parse results into nodes and relationships
        nodes_dict: Dict[str, GraphNode] = {}
        relationships: List[GraphRelationship] = []
        
        for path in results:
            for i, element in enumerate(path):
                if 'label' in element:
                    # Vertex
                    node_id = str(element['id'])
                    if node_id not in nodes_dict:
                        nodes_dict[node_id] = GraphNode(
                            id=node_id,
                            label=element['label'],
                            properties={k: v for k, v in element.items() 
                                       if k not in ['id', 'label']}
                        )
                
                elif 'outV' in element and 'inV' in element:
                    # Edge
                    relationships.append(GraphRelationship(
                        id=str(element['id']),
                        type=element.get('label', 'RELATED_TO'),
                        source_id=str(element['outV']),
                        target_id=str(element['inV']),
                        properties={k: v for k, v in element.items() 
                                   if k not in ['id', 'label', 'outV', 'inV']}
                    ))
        
        execution_time = (datetime.utcnow() - start_time).total_seconds() * 1000
        
        logger.info(
            f"Graph traversal completed",
            extra={
                "nodes": len(nodes_dict),
                "relationships": len(relationships),
                "execution_time_ms": execution_time
            }
        )
        
        return GraphTraversalResponse(
            nodes=list(nodes_dict.values()),
            relationships=relationships,
            traversal_depth=request.max_depth,
            total_nodes=len(nodes_dict),
            total_relationships=len(relationships)
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Graph traversal failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Graph traversal error: {str(e)}")


@app.post("/tools/graph/cypher", response_model=CypherQueryResponse)
async def execute_cypher_query(request: CypherQueryRequest):
    """
    MCP Tool: Execute a Cypher query on Neptune Analytics.
    
    Allows complex graph pattern matching and filtering.
    """
    start_time = datetime.utcnow()
    
    logger.info(
        f"Cypher query requested",
        extra={"query": request.query[:200]}  # Log first 200 chars
    )
    
    try:
        results = await neptune_client.execute_cypher(
            request.query,
            request.parameters
        )
        
        execution_time = (datetime.utcnow() - start_time).total_seconds() * 1000
        
        logger.info(
            f"Cypher query completed",
            extra={
                "row_count": len(results),
                "execution_time_ms": execution_time
            }
        )
        
        return CypherQueryResponse(
            results=results,
            row_count=len(results),
            execution_time_ms=execution_time
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Cypher query execution failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Cypher query error: {str(e)}")


if __name__ == "__main__":
    logger.info(
        f"Starting Neptune Analytics MCP Server",
        extra={
            "host": settings.mcp_server_host,
            "port": settings.mcp_server_port,
            "graph_id": settings.neptune_graph_id
        }
    )
    
    uvicorn.run(
        "backend.mcp_server:app",
        host=settings.mcp_server_host,
        port=settings.mcp_server_port,
        reload=settings.debug,
        log_level=settings.log_level.lower()
    )
