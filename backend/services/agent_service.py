# backend/services/agent_service.py
"""
LangGraph-based agent service for hybrid RAG with Neptune Analytics and OpenSearch.
Orchestrates vector search, graph traversal, and Cypher query tools.
"""

import logging
from typing import List, Dict, Any, Optional, AsyncIterator
from datetime import datetime
import httpx
import json 

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_core.tools import Tool
from langchain_aws import ChatBedrockConverse
from langgraph.prebuilt import create_react_agent
from langgraph.graph import StateGraph, END

from backend.config import settings, get_boto3_client
from backend.models.chat import SourceReference, ChatMessage, MessageRole


logger = logging.getLogger(__name__)


# System prompt for the GraphRAG agent
AGENT_SYSTEM_PROMPT = """You are a concise document Q&A assistant with access to vector search, graph traversal, and Cypher query tools.

**CRITICAL: Your response text ends BEFORE any source information. The system automatically extracts sources from tool results and displays them separately.**

**Response Rules:**

1. **Be Brief & Direct**:
   - Give short, crisp answers (2-4 sentences max)
   - Answer the exact question asked - no extra information
   - Use bullet points for lists
   - Avoid lengthy explanations

2. **Search Strategy**:
   - Start with vector_search (retrieves 20 chunks)
   - Review all results - answers may be in lower-ranked chunks
   - Use graph_traverse for relationship exploration
   - Use cypher_query for complex patterns

3. **Response Format - ABSOLUTELY NO SOURCE SECTIONS**:
   - Write in PLAIN TEXT only - NO markdown formatting (no **, ##, ###, ---)
   - Your response MUST END after answering the question
   - Do NOT add ANY source sections, lists, or references at the end
   - Do NOT write "Sources:", "References:", "📚 Sources", or similar
   - Do NOT write "---" or dividers before listing sources
   - Do NOT write "[1]", "[2]", etc. with source details
   - The system extracts sources automatically from tool outputs

4. **Citations** (inline only, optional):
   - You MAY reference sources naturally in your text: "According to [Document Name]..."
   - Keep inline quotes brief (max 50 chars)
   - Then STOP - do not add source lists

5. **Where Your Response MUST END**:
   - After answering the question
   - After any brief supporting detail
   - BEFORE any source listing

**Example CORRECT Response:**
When leaving the company, you must return the laptop to the IT department on your last day of work. Before returning, back up important files and delete all personal or sensitive data. The IT department will inspect the laptop for condition and functionality, and you may be liable for repair or replacement costs if it's damaged or missing parts.

**Example WRONG Response (DO NOT DO THIS):**
When leaving the company, you must return the laptop to IT.

---

### 📚 Sources

[1] **laptoppolicy 1.docx** - Unknown
> "text..."
_(Relevance: 0.00%)_

[WRONG - Do not add source sections!]

**Remember: Answer the question, then STOP. No source lists!**
"""


class AgentService:
    """
    LangGraph-based agent service for hybrid GraphRAG.
    Coordinates vector search (OpenSearch) and graph operations (Neptune).
    """
    
    def __init__(self):
        self.llm = self._create_llm()
        self.tools = self._create_tools()
        self.agent = self._create_agent()
        self.mcp_client = httpx.AsyncClient(base_url=settings.mcp_server_url, timeout=30.0)
    
    def _create_llm(self) -> ChatBedrockConverse:
        """Create Bedrock LLM for the agent (us.amazon.nova-pro-v1:0)."""
        # Use properly configured boto3 client with credentials and timeouts
        bedrock_client = get_boto3_client('bedrock-runtime')
        
        return ChatBedrockConverse(
            client=bedrock_client,
            model=settings.bedrock_chat_model_id,
            region_name=settings.aws_region,
            temperature=0.1,
            max_tokens=768,  # Reduced for more concise responses
        )

    def _create_tools(self) -> List[Tool]:
        """Create LangChain tools for the agent."""
        
        async def vector_search_tool(query: str, top_k: int = 20) -> str:
            """
            Semantic vector search across document chunks.
            Uses Neptune vector search if enabled, otherwise OpenSearch.
            
            Args:
                query: Natural language search query
                top_k: Number of results to return (default 20, increased for better recall)
            
            Returns:
                JSON string with search results containing chunks and metadata
            """
            try:
                # Use Neptune vector search or OpenSearch based on config
                if settings.use_neptune_vector_search:
                    from backend.services.neptune_vector_service import neptune_vector_service
                    results = await neptune_vector_service.search(query, top_k=top_k)
                else:
                    from backend.services.vector_service import vector_service
                    results = await vector_service.search(query, top_k=top_k)
                
                # Format results for agent consumption
                formatted_results = {
                    "chunks": [
                        {
                            "content": result["content"],
                            "metadata": {
                                "source_document": result["metadata"].get("source_document", "Unknown"),
                                "section_header": result["metadata"].get("section_header", "N/A"),
                                "page_number": result["metadata"].get("page_number"),
                                "chunk_index": result["metadata"].get("chunk_index", 0),
                            },
                            "score": result["score"],
                            "chunk_id": result["chunk_id"]
                        }
                        for result in results
                    ],
                    "total_results": len(results)
                }
                
                import json
                return json.dumps(formatted_results, indent=2)
            
            except Exception as e:
                logger.error(f"Vector search tool error: {e}", exc_info=True)
                return f"Error executing vector search: {str(e)}"
        
        async def graph_traverse_tool(entity_id: str, max_depth: int = 2, relationship_type: Optional[str] = None) -> str:
            """
            Traverse the knowledge graph from a starting entity via Neptune Analytics MCP server.
            
            Args:
                entity_id: Starting entity/node ID
                max_depth: Maximum traversal depth (1-4, default 2)
                relationship_type: Filter by specific relationship type (optional)
            
            Returns:
                JSON string with connected nodes and relationships
            """
            try:
                response = await self.mcp_client.post(
                    "/tools/graph/traverse",
                    json={
                        "entity_id": entity_id,
                        "max_depth": max_depth,
                        "relationship_type": relationship_type,
                        "limit": 20
                    }
                )
                response.raise_for_status()
                return response.text
            
            except Exception as e:
                logger.error(f"Graph traverse tool error: {e}", exc_info=True)
                return f"Error executing graph traversal: {str(e)}"
        
        async def cypher_query_tool(query: str) -> str:
            """
            Execute an OpenCypher query on Neptune Analytics via MCP server.
            
            Args:
                query: OpenCypher query string
            
            Returns:
                JSON string with query results
            
            Example:
                MATCH (d:Document)-[:CONTAINS]->(s:Section)
                WHERE d.name = 'Contract_ABC.pdf'
                RETURN s.heading, s.content
            """
            try:
                response = await self.mcp_client.post(
                    "/tools/graph/cypher",
                    json={"query": query}
                )
                response.raise_for_status()
                return response.text
            
            except Exception as e:
                logger.error(f"Cypher query tool error: {e}", exc_info=True)
                return f"Error executing Cypher query: {str(e)}"
        
        # Create LangChain Tool objects
        return [
            Tool(
                name="vector_search",
                description=(
                    "Semantic similarity search across document chunks. "
                    "Use this to find relevant information based on meaning. "
                    "Input: natural language query string. "
                    "Returns: list of relevant chunks with document metadata and scores."
                ),
                func=vector_search_tool,
                coroutine=vector_search_tool
            ),
            Tool(
                name="graph_traverse",
                description=(
                    "Traverse the knowledge graph from a starting entity. "
                    "Use this to explore relationships and connected concepts. "
                    "Input: entity_id (required), max_depth (1-4), relationship_type (optional). "
                    "Returns: connected nodes and relationships with properties."
                ),
                func=graph_traverse_tool,
                coroutine=graph_traverse_tool
            ),
            Tool(
                name="cypher_query",
                description=(
                    "Execute complex graph pattern queries using OpenCypher. "
                    "Use this for multi-hop reasoning or specific entity patterns. "
                    "Input: OpenCypher query string. "
                    "Returns: query results as JSON."
                ),
                func=cypher_query_tool,
                coroutine=cypher_query_tool
            ),
        ]
    
    def _create_agent(self):
        """Create the LangGraph ReAct agent."""
        # Using LangGraph's prebuilt ReAct agent
        return create_react_agent(
            model=self.llm,
            tools=self.tools,
            state_modifier=AGENT_SYSTEM_PROMPT
        )
    def _strip_source_claims(self, text: str) -> str:
        """Remove any source sections or references that the agent may have added."""
        import re

        # Strip everything after common source section markers
        text = re.sub(r"\n?---+\s*\n.*", "", text, flags=re.DOTALL)  # --- dividers
        text = re.sub(r"\n?###\s*📚\s*Sources.*", "", text, flags=re.DOTALL)  # ### 📚 Sources
        text = re.sub(r"\n?##\s*Source.*", "", text, flags=re.DOTALL)  # ## Source Reference:
        text = re.sub(r"\n?\*\*Source References?:?\*\*.*", "", text, flags=re.DOTALL)
        text = re.sub(r"\n?Sources?:?\s*\n\[\d+\].*", "", text, flags=re.DOTALL)  # Sources: [1] ...
        
        # Strip numbered source lists like [1], [2], etc.
        text = re.sub(r"\n?\[\d+\]\s*\*\*[^*]+\*\*.*", "", text, flags=re.DOTALL)
        
        # Strip inline source references
        text = re.sub(r"\[[^\]]*page\s+\d+[^\]]*\]", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\[[^\]]*section\s+[^\]]*\]", "", text, flags=re.IGNORECASE)
        
        # Clean up excessive newlines
        text = re.sub(r"\n{3,}", "\n\n", text).strip()

        if not text.strip():
            return (
                "I found some relevant information, but I couldn’t attach verified "
                "source references for this response."
            )

        return text


    async def chat(
        self,
        message: str,
        conversation_history: List[ChatMessage],
        max_sources: int = 5
    ) -> tuple[str, List[SourceReference]]:
        """
        Process a chat message using the hybrid GraphRAG agent.

        Args:
            message: User's question
            conversation_history: Previous conversation messages
            max_sources: Maximum source references to return

        Returns:
            Tuple of (assistant_response, source_references)
        """
        start_time = datetime.utcnow()
        tool_results = []

        try:
            messages = []

            for msg in conversation_history[-10:]:
                if msg.role == MessageRole.USER:
                    messages.append(HumanMessage(content=msg.content))
                elif msg.role == MessageRole.ASSISTANT:
                    messages.append(AIMessage(content=msg.content))

            messages.append(HumanMessage(content=message))

            logger.info(f"Invoking agent with message: {message[:100]}...")

            response_chunks = []
            async for event in self.agent.astream_events({"messages": messages}, version="v1"):
                if event.get("event") == "on_tool_end":
                    tool_name = event.get("name", "")
                    tool_output = event.get("data", {}).get("output", "")

                    logger.debug(f"Tool executed: {tool_name}")

                    try:
                        # Normalise LangGraph tool output into a JSON-friendly structure.
                        # Tool outputs may be strings or objects with a `.content` field
                        # containing the JSON we returned from the tool.
                        if isinstance(tool_output, str):
                            raw_output = tool_output
                        elif hasattr(tool_output, "content"):
                            raw_output = tool_output.content
                        elif isinstance(tool_output, dict) and "content" in tool_output:
                            raw_output = tool_output["content"]
                        else:
                            raw_output = str(tool_output)

                        if isinstance(raw_output, str):
                            text = raw_output.strip()
                            parsed_output = (
                                json.loads(text)
                                if text.startswith("{") or text.startswith("[")
                                else {"raw": raw_output}
                            )
                        else:
                            parsed_output = raw_output

                        tool_results.append(parsed_output)
                    except Exception:
                        tool_results.append({"raw": str(tool_output)})

                elif event.get("event") == "on_chat_model_stream" and event.get("data", {}).get("chunk"):
                    chunk = event["data"]["chunk"]
                    if hasattr(chunk, "content"):
                        if isinstance(chunk.content, str):
                            response_chunks.append(chunk.content)
                        elif isinstance(chunk.content, list):
                            for part in chunk.content:
                                if isinstance(part, dict) and part.get("type") == "text":
                                    response_chunks.append(part.get("text", ""))
                                elif hasattr(part, "text"):
                                    response_chunks.append(part.text)

            response_message = "".join(response_chunks).strip() if response_chunks else ""

            if not response_message:
                result = await self.agent.ainvoke({"messages": messages})
                final_content = result["messages"][-1].content

                if isinstance(final_content, str):
                    response_message = final_content
                elif isinstance(final_content, list):
                    text_parts = []
                    for part in final_content:
                        if isinstance(part, dict) and part.get("type") == "text":
                            text_parts.append(part.get("text", ""))
                        elif hasattr(part, "text"):
                            text_parts.append(part.text)
                    response_message = "".join(text_parts).strip()
                else:
                    response_message = str(final_content)
            logger.info(f"Tool results for extraction: {json.dumps(tool_results, default=str)[:3000]}")
            sources = self._extract_source_references(
                response_message,
                tool_results,
                max_sources
            )

            # ALWAYS strip source sections from the message, regardless of whether sources were found
            response_message = self._strip_source_claims(response_message)

            execution_time = (datetime.utcnow() - start_time).total_seconds()
            logger.info(
                "Agent response completed",
                extra={
                    "execution_time_s": execution_time,
                    "source_count": len(sources),
                    "response_length": len(response_message),
                    "tools_called": len(tool_results)
                }
            )

            return response_message, sources

        except Exception as e:
            logger.error(f"Agent chat error: {e}", exc_info=True)
            raise


    async def stream_chat(
        self,
        message: str,
        conversation_history: List[ChatMessage]
    ) -> AsyncIterator[str]:
        """
        Stream chat response using SSE.

        Args:
            message: User's question
            conversation_history: Previous conversation

        Yields:
            Response chunks as they are generated
        """
        messages = []
        for msg in conversation_history[-10:]:
            if msg.role == MessageRole.USER:
                messages.append(HumanMessage(content=msg.content))
            elif msg.role == MessageRole.ASSISTANT:
                messages.append(AIMessage(content=msg.content))
        messages.append(HumanMessage(content=message))

        try:
            async for chunk in self.agent.astream({"messages": messages}):
                if "messages" in chunk and chunk["messages"]:
                    content = chunk["messages"][-1].content
                    if content:
                        yield content

        except Exception as e:
            logger.error(f"Agent streaming error: {e}", exc_info=True)
            yield f"\n\nError: {str(e)}"


    def _extract_source_references(
        self,
        response: str,
        tool_results: List[Dict[str, Any]],
        max_sources: int
    ) -> List[SourceReference]:
        """
        Extract structured source references from tool results.

        Parses vector search and graph query results to build SourceReference objects
        with verbatim clause citations.

        Args:
            response: Agent's final response text
            tool_results: Results from vector_search and graph tools
            max_sources: Maximum sources to return

        Returns:
            List of SourceReference objects with citations
        """
        logger.info(f"Extracting sources from {len(tool_results)} tool results")
        sources = []
        seen_chunks = set()

        for tool_result in tool_results:
            # If the tool result is a raw JSON string or wrapped as {"raw": "...json..."},
            # normalise it into a dict/list so we can consistently look for "chunks".
            try:
                if isinstance(tool_result, str):
                    text = tool_result.strip()
                    if text.startswith("{") or text.startswith("["):
                        tool_result = json.loads(text)
                elif (
                    isinstance(tool_result, dict)
                    and "raw" in tool_result
                    and isinstance(tool_result["raw"], str)
                ):
                    raw_text = tool_result["raw"].strip()
                    if raw_text.startswith("{") or raw_text.startswith("["):
                        tool_result = json.loads(raw_text)
            except Exception:
                # If normalisation fails, continue with the original structure
                pass

            if isinstance(tool_result, dict) and "chunks" in tool_result:
                for chunk_data in tool_result.get("chunks", [])[:max_sources]:
                    chunk_id = chunk_data.get("chunk_id", "")

                    if chunk_id in seen_chunks:
                        continue
                    seen_chunks.add(chunk_id)

                    metadata = chunk_data.get("metadata", {})
                    content = chunk_data.get("content", "")
                    
                    # Strip context header from content (added during ingestion for embedding)
                    # Format: "Document: X | Section: Y | Page: Z\n\nActual content..."
                    if content.startswith("Document:") and "\n\n" in content:
                        # Extract just the actual content after the header
                        content = content.split("\n\n", 1)[1].strip()

                    source_ref = SourceReference(
                        document_name=metadata.get("source_document", "Unknown"),
                        section_heading=metadata.get("section_header", "N/A"),
                        page_number=metadata.get("page_number"),
                        verbatim_clause=content,
                        relevance_score=chunk_data.get("score", 0.0),
                        chunk_id=chunk_id
                    )
                    sources.append(source_ref)

            elif isinstance(tool_result, list):
                for item in tool_result[:max_sources]:
                    if isinstance(item, dict):
                        chunk_id = item.get("chunk_id", "")

                        if chunk_id in seen_chunks:
                            continue
                        seen_chunks.add(chunk_id)

                        metadata = item.get("metadata", {})
                        content = item.get("content", "")
                        
                        # Strip context header from content (added during ingestion for embedding)
                        if content.startswith("Document:") and "\n\n" in content:
                            content = content.split("\n\n", 1)[1].strip()

                        source_ref = SourceReference(
                            document_name=metadata.get("source_document", "Unknown"),
                            section_heading=metadata.get("section_header", "N/A"),
                            page_number=metadata.get("page_number"),
                            verbatim_clause=content,
                            relevance_score=item.get("score", 0.0),
                            chunk_id=chunk_id
                        )
                        sources.append(source_ref)

        sources.sort(key=lambda x: x.relevance_score, reverse=True)
        return sources[:max_sources]


    async def close(self):
        """Close HTTP clients."""
        await self.mcp_client.aclose()


# Global agent service instance
agent_service = AgentService()
