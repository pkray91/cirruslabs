# backend/services/citation_service.py
"""
Citation formatting service for structured source references.
Enhances agent responses with properly formatted citations.
"""

import logging
import re
from typing import List, Tuple

from backend.models.chat import SourceReference


logger = logging.getLogger(__name__)


class CitationService:
    """Service for formatting and appending citations to agent responses."""
    
    @staticmethod
    def format_citation(source: SourceReference, index: int) -> str:
        """
        Format a single source reference as a citation.
        
        Args:
            source: SourceReference object
            index: Citation number (1-indexed)
        
        Returns:
            Formatted citation string
        """
        page_info = f", Page {source.page_number}" if source.page_number else ""
        
        citation = (
            f"[{index}] **{source.document_name}** - "
            f"{source.section_heading}{page_info}\n"
            f"    > \"{source.verbatim_clause[:200]}{'...' if len(source.verbatim_clause) > 200 else ''}\"\n"
            f"    _(Relevance: {source.relevance_score:.2%})_"
        )
        
        return citation
    
    @staticmethod
    def append_citations_to_response(
        response: str,
        sources: List[SourceReference]
    ) -> str:
        """
        Append formatted citations to agent response.
        
        Args:
            response: Agent's response text
            sources: List of source references
        
        Returns:
            Response with appended citations section
        """
        if not sources:
            return response
        
        # Build citations section
        citations_section = "\n\n---\n\n### 📚 Sources\n\n"
        
        for idx, source in enumerate(sources, start=1):
            citation = CitationService.format_citation(source, idx)
            citations_section += f"{citation}\n\n"
        
        return response + citations_section
    
    @staticmethod
    def inject_inline_citations(
        response: str,
        sources: List[SourceReference]
    ) -> Tuple[str, str]:
        """
        Inject inline citation markers into response and append full references.
        
        This is more advanced - it attempts to match response content to source chunks
        and insert [n] markers inline.
        
        Args:
            response: Agent response text
            sources: List of source references
        
        Returns:
            Tuple of (response_with_inline_citations, citations_section)
        """
        # For Phase 4, we'll use the simpler append approach
        # This can be enhanced in future with NLP matching
        
        citations_section = "\n\n---\n\n### 📚 Sources\n\n"
        
        for idx, source in enumerate(sources, start=1):
            citation = CitationService.format_citation(source, idx)
            citations_section += f"{citation}\n\n"
        
        # Simple inline injection: Look for exact phrase matches
        # and add [n] markers (basic implementation)
        modified_response = response
        
        for idx, source in enumerate(sources, start=1):
            # Try to find snippet of verbatim clause in response
            snippet = source.verbatim_clause[:50].strip()
            if snippet and snippet.lower() in modified_response.lower():
                # Add citation marker after the matched text
                pattern = re.escape(snippet)
                modified_response = re.sub(
                    f"({pattern})",
                    rf"\1 [{idx}]",
                    modified_response,
                    count=1,
                    flags=re.IGNORECASE
                )
        
        return modified_response, citations_section


# Global citation service instance
citation_service = CitationService()
