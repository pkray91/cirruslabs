"""
ISO compliance readiness analysis service.
Orchestrates document mapping and compliance analysis using Bedrock (Claude).
"""

import logging
import json
import uuid
import io
import asyncio
from typing import List, Dict, Any
from datetime import datetime

from pypdf import PdfReader
from docx import Document as DocxDocument

from backend.config import settings, get_boto3_client
from backend.models.compliance import (
    ISOStandard,
    GRCDomain,
    DocumentMapping,
    ComplianceEvidence,
    ComplianceGap,
    ComplianceAnalysisResult,
    ConsolidatedView,
    ComplianceResponse
)
from backend.services.providers.bedrock_provider import BedrockProvider
from backend.services.document_service import document_service


logger = logging.getLogger(__name__)


# Prompt template for document-to-ISO mapping
DOCUMENT_MAPPING_PROMPT = """You are an expert in ISO standards and GRC (Governance, Risk, Compliance) domains.

Your task is to analyze the following policy document and classify it according to relevant ISO standards.

**Analysis Requirements:**
1. **Document Type**: Identify the specific type of policy (e.g., AI Governance Policy, Laptop Security Policy, Employee Handbook, Data Privacy Policy)
2. **Policy Domain**: Identify the primary domain this policy addresses
3. **Primary ISO Standard**: Determine the SINGLE most relevant ISO standard
4. **Secondary ISO Standards**: List any other related ISO standards (can be empty)
5. **GRC Strength Areas**: Identify which GRC domains this policy primarily addresses
6. **Confidence Score**: Rate your confidence in this mapping (0.0-1.0)
7. **Rationale**: Provide a clear justification for your classification

**Available ISO Standards:**
- ISO27001: Information security management systems
- ISO27002: Information security controls
- ISO27017: Cloud security controls
- ISO27018: Cloud privacy controls
- ISO27701: Privacy information management
- ISO22301: Business continuity management
- ISO20000: IT service management
- ISO37301: Compliance management systems
- ISO42001: AI management systems
- ISO45001: Occupational health and safety

**Available GRC Domains:**
- Governance
- Risk Management
- Compliance
- Privacy
- Technical Security
- Operational Security
- Human Resources
- Physical Security
- AI Governance
- Business Continuity

**Output Format:**
Return ONLY a valid JSON object with this exact structure (no markdown, no code blocks, no additional text):

{{
  "document_name": "exact filename from input",
  "detected_document_type": "specific policy type",
  "policy_domain": "primary domain",
  "primary_iso": "ISO27001",
  "secondary_iso": ["ISO27701", "ISO27002"],
  "grc_strength": ["Governance", "Privacy"],
  "mapping_confidence": 0.95,
  "mapping_rationale": "Clear explanation of why this document maps to these standards, referencing specific content"
}}

**Critical Requirements:**
- Return ONLY the JSON object, no other text before or after
- Do not wrap the JSON in markdown code blocks
- Do not include any explanatory text outside the JSON
- Always identify exactly ONE primary_iso
- secondary_iso can be an empty list [] if no other standards apply
- grc_strength must contain at least one domain
- mapping_confidence must be a number between 0.0 and 1.0
- mapping_rationale must be concise (2-3 sentences max) and reference specific document content

---

**Document to Analyze:**

**Filename:** {document_name}

**Content:**
{document_content}

---

Provide your analysis as valid JSON only:
"""


# Prompt template for ISO compliance readiness analysis
ISO_READINESS_PROMPT = """You are an expert ISO compliance auditor conducting a readiness assessment for {target_iso}.

**Document Context from Mapping Phase:**
- **Primary ISO Standard:** {primary_iso}
- **Secondary ISO Standards:** {secondary_iso}
- **GRC Domains:** {grc_domains}
- **Document Type:** {document_type}

**Your Task:**
Analyze the policy document below against {target_iso} requirements. Focus your analysis on control areas most relevant to the GRC domains: {grc_domains}.

**Analysis Requirements:**

1. **Readiness Score (0.0-1.0)**: Overall compliance readiness
2. **Executive Summary**: 2-3 sentence high-level assessment
3. **Compliant Areas**: List controls with FULL compliance (max 10 controls):
   - Control ID (e.g., A.5.1)
   - Control title
   - Evidence quote (key phrase, max 150 chars)
   - Document section/clause reference
4. **Partially Compliant Areas**: Controls with PARTIAL compliance (max 10 controls)
5. **Missing Controls**: Controls with significant gaps (max 15 controls)
   - Include severity (high/medium/low)
   - Include brief remediation (max 100 chars)
   - Include priority (critical/high/medium/low)
6. **Evidence Found**: Summary list (max 5 items)
7. **Remediation Recommendations**: Top 5-10 prioritized actions
8. **Priority Levels**: Count of gaps by priority
9. **Limitations**: 1-2 sentence statement

**Critical Rules:**
- DO NOT claim compliance without evidence from the document
- If a control is not mentioned in the document, it goes in missing_controls
- Evidence must be concise key phrases (max 150 chars)
- Be conservative in readiness scoring - require explicit evidence
- If uncertain about a control, mark as partially_compliant or missing
- Keep all text fields concise to stay within token limits

**Output Format:**
Return ONLY a valid JSON object (no markdown code blocks, no explanations):

{{
  "target_iso": "{target_iso}",
  "readiness_score": 0.75,
  "executive_summary": "2-3 sentence summary",
  "compliant_areas": [
    {{
      "control_id": "A.5.1",
      "control_title": "Policies for information security",
      "evidence_text": "Key phrase (max 150 chars)",
      "document_section": "Section 2.1",
      "page_number": 3
    }}
  ],
  "partially_compliant_areas": [
    {{
      "control_id": "A.8.2",
      "control_title": "Information classification",
      "evidence_text": "Partial evidence (max 150 chars)",
      "document_section": "Section 4.3",
      "page_number": null
    }}
  ],
  "missing_controls": [
    {{
      "control_id": "A.12.1",
      "control_title": "Operational procedures and responsibilities",
      "severity": "high",
      "gap_description": "Brief gap description (max 100 chars)",
      "remediation": "Brief action (max 100 chars)",
      "priority": "high"
    }}
  ],
  "evidence_found": [
    "Evidence type 1",
    "Evidence type 2"
  ],
  "remediation_recommendations": [
    "1. Action item (brief)",
    "2. Action item (brief)"
  ],
  "priority_levels": {{
    "critical": 0,
    "high": 2,
    "medium": 5,
    "low": 3
  }},
  "limitations": "1-2 sentence limitation statement"
}}

**Critical Requirements:**
- Return ONLY the JSON object, no markdown blocks, no extra text
- Keep all text fields concise (see max lengths above)
- All arrays must be present, use [] if empty
- Prioritize most important controls (max 10 compliant, 10 partial, 15 missing)

---

**Document to Analyze:**

**Filename:** {document_name}

**Content:**
{document_content}

---

Provide your compliance analysis as valid JSON only:
"""


class ComplianceService:
    """Service for ISO compliance readiness analysis."""
    
    def __init__(self):
        """Initialize compliance service with Bedrock provider."""
        try:
            self.llm_provider = BedrockProvider()
            logger.info("Compliance service initialized with Bedrock provider")
        except ValueError as e:
            logger.warning(f"Failed to initialize Bedrock provider: {e}. Compliance endpoints will be unavailable.")
            self.llm_provider = None
    
    async def analyze_compliance(
        self,
        document_ids: List[str],
        target_iso: ISOStandard | None = None,
        include_mapping: bool = True,
        include_consolidated: bool = True
    ) -> ComplianceResponse:
        """
        Perform ISO compliance readiness analysis on one or more documents.
        
        Args:
            document_ids: List of document IDs (stored in S3)
            target_iso: Target ISO standard to analyze against (optional - uses automapped primary_iso if None)
            include_mapping: Include document mapping phase
            include_consolidated: Include consolidated multi-doc view
        
        Returns:
            ComplianceResponse with mappings, analyses, and consolidated view
        
        Raises:
            ValueError: If Gemini provider not configured
            FileNotFoundError: If document not found in S3
        """
        if not self.llm_provider:
            raise ValueError("Compliance analysis not available - Gemini API key not configured")
        
        start_time = datetime.utcnow()
        request_id = str(uuid.uuid4())
        
        target_iso_str = target_iso.value if target_iso else "auto-mapped"
        logger.info(
            f"Starting compliance analysis for {len(document_ids)} document(s) against {target_iso_str}",
            extra={"request_id": request_id, "document_count": len(document_ids)}
        )
        
        # Step 1: Fetch and extract documents
        documents = await self._fetch_documents(document_ids)
        
        # Step 2: Document mapping phase (always run if target_iso is None)
        mappings = []
        if include_mapping or target_iso is None:
            mappings = await self._map_documents_to_iso(documents)
        
        # If target_iso not provided, use primary_iso from first document's mapping
        if target_iso is None:
            if not mappings or len(mappings) == 0:
                raise ValueError("Cannot auto-map ISO standard - mapping phase failed")
            target_iso = mappings[0].primary_iso
            logger.info(f"Auto-mapped to {target_iso.value} based on document analysis")
        
        # Step 3: Compliance readiness analysis
        analyses = await self._analyze_readiness(
            documents, mappings, target_iso
        )
        
        # Step 4: Consolidate multi-document results
        consolidated = None
        if include_consolidated and len(document_ids) > 1:
            consolidated = self._consolidate_results(mappings, analyses)
        
        execution_time = (datetime.utcnow() - start_time).total_seconds()
        
        logger.info(
            f"Compliance analysis completed in {execution_time:.2f}s",
            extra={
                "request_id": request_id,
                "execution_time_s": execution_time,
                "documents_analyzed": len(document_ids)
            }
        )
        
        return ComplianceResponse(
            request_id=request_id,
            timestamp=datetime.utcnow(),
            target_iso=target_iso,
            mappings=mappings,
            analyses=analyses,
            consolidated_view=consolidated,
            metadata={
                "execution_time_s": execution_time,
                "documents_processed": len(document_ids),
                "provider": self.llm_provider.get_provider_name()
            }
        )
    
    async def _fetch_documents(
        self, document_ids: List[str]
    ) -> List[Dict[str, Any]]:
        """
        Fetch documents from S3 and extract text.
        
        Args:
            document_ids: List of document IDs
        
        Returns:
            List of dicts with document_id, filename, content
        """
        documents = []
        
        for doc_id in document_ids:
            try:
                # Try to find the document in S3
                # Pattern: {prefix}{document_id}/{filename}
                # We need to list objects in the prefix to find the filename
                s3_client = get_boto3_client("s3")
                
                prefix = f"{settings.s3_prefix}{doc_id}/"
                response = s3_client.list_objects_v2(
                    Bucket=settings.s3_bucket_name,
                    Prefix=prefix
                )
                
                if 'Contents' not in response or len(response['Contents']) == 0:
                    raise FileNotFoundError(f"Document {doc_id} not found in S3")
                
                # Get first file in this document folder
                s3_key = response['Contents'][0]['Key']
                filename = s3_key.split('/')[-1]
                
                # Download document
                file_content = await document_service.download_document(
                    document_id=doc_id,
                    filename=filename
                )
                
                # Extract text
                text = self._extract_text_from_file(file_content, filename)
                
                documents.append({
                    "document_id": doc_id,
                    "filename": filename,
                    "content": text
                })
                
                logger.info(f"Fetched document: {filename} ({len(text)} chars)")
            
            except Exception as e:
                logger.error(f"Failed to fetch document {doc_id}: {e}", exc_info=True)
                raise
        
        return documents
    
    def _extract_text_from_file(self, file_content: bytes, filename: str) -> str:
        """
        Extract text from PDF, DOCX, or TXT file.
        
        Args:
            file_content: Binary file content
            filename: Filename (used to determine type)
        
        Returns:
            Extracted plain text
        """
        try:
            filename_lower = filename.lower()
            
            if filename_lower.endswith('.pdf'):
                return self._extract_text_from_pdf(file_content)
            
            elif filename_lower.endswith('.docx'):
                return self._extract_text_from_docx(file_content)
            
            elif filename_lower.endswith('.txt'):
                return file_content.decode('utf-8')
            
            else:
                raise ValueError(f"Unsupported file type: {filename}")
        
        except Exception as e:
            logger.error(f"Text extraction failed for {filename}: {e}", exc_info=True)
            raise
    
    def _extract_text_from_pdf(self, file_content: bytes) -> str:
        """Extract text from PDF."""
        pdf_reader = PdfReader(io.BytesIO(file_content))
        text_parts = []
        
        for page in pdf_reader.pages:
            text = page.extract_text()
            if text.strip():
                text_parts.append(text)
        
        return "\n\n".join(text_parts)
    
    def _extract_text_from_docx(self, file_content: bytes) -> str:
        """Extract text from DOCX."""
        doc = DocxDocument(io.BytesIO(file_content))
        paragraphs = []
        
        for para in doc.paragraphs:
            if para.text.strip():
                paragraphs.append(para.text)
        
        return "\n\n".join(paragraphs)
    
    async def _map_documents_to_iso(
        self, documents: List[Dict[str, Any]]
    ) -> List[DocumentMapping]:
        """
        Phase 1: Map each document to relevant ISO standards.
        
        Args:
            documents: List of document dicts
        
        Returns:
            List of DocumentMapping objects
        """
        mappings = []
        
        for doc in documents:
            max_retries = 3
            retry_count = 0
            mapping = None
            error_message = "Unknown error"
            
            while retry_count < max_retries and mapping is None:
                try:
                    # Build mapping prompt
                    prompt = DOCUMENT_MAPPING_PROMPT.format(
                        document_name=doc["filename"],
                        document_content=doc["content"][:15000]  # Limit to ~15k chars
                    )
                    
                    # Call LLM with JSON response format enforcement
                    response = await self.llm_provider.generate_completion(
                        prompt=prompt,
                        temperature=0.1,
                        max_tokens=4096,  # Increased from 2048 to avoid truncation
                        response_format="json"  # Force JSON output
                    )
                    
                    # Parse JSON response
                    mapping_data = self._parse_json_response(response)
                    
                    # Validate and create DocumentMapping
                    mapping = DocumentMapping(**mapping_data)
                    
                    logger.info(
                        f"Mapped document {doc['filename']} to {mapping.primary_iso.value}",
                        extra={"document": doc["filename"], "primary_iso": mapping.primary_iso.value}
                    )
                
                except Exception as e:
                    error_message = str(e)
                    retry_count += 1
                    
                    if retry_count < max_retries:
                        logger.warning(
                            f"Document mapping attempt {retry_count} failed for {doc['filename']}, retrying...",
                            extra={"error": error_message, "retry": retry_count}
                        )
                        await asyncio.sleep(1)  # Brief delay before retry
                    else:
                        logger.error(
                            f"Document mapping failed after {max_retries} attempts for {doc['filename']}: {e}",
                            exc_info=True
                        )
            
            # If mapping succeeded, add it; otherwise create fallback
            if mapping:
                mappings.append(mapping)
            else:
                # Create fallback mapping
                mappings.append(DocumentMapping(
                    document_name=doc["filename"],
                    detected_document_type="Unknown",
                    policy_domain="Unknown",
                    primary_iso=ISOStandard.ISO27001,  # Default fallback
                    secondary_iso=[],
                    grc_strength=[GRCDomain.GOVERNANCE],
                    mapping_confidence=0.0,
                    mapping_rationale=f"Automatic mapping failed: {error_message}"
                ))
        
        return mappings
    
    async def _analyze_readiness(
        self,
        documents: List[Dict[str, Any]],
        mappings: List[DocumentMapping],
        target_iso: ISOStandard
    ) -> List[ComplianceAnalysisResult]:
        """
        Phase 2: Analyze compliance readiness for each document.
        
        Args:
            documents: List of document dicts
            mappings: Corresponding document mappings
            target_iso: Target ISO standard
        
        Returns:
            List of ComplianceAnalysisResult objects
        """
        analyses = []
        
        for idx, doc in enumerate(documents):
            try:
                # Get corresponding mapping (or use defaults)
                if idx < len(mappings):
                    mapping = mappings[idx]
                else:
                    mapping = DocumentMapping(
                        document_name=doc["filename"],
                        detected_document_type="Unknown",
                        policy_domain="Unknown",
                        primary_iso=target_iso,
                        secondary_iso=[],
                        grc_strength=[GRCDomain.GOVERNANCE],
                        mapping_confidence=0.5,
                        mapping_rationale="Using default mapping"
                    )
                
                # Build readiness prompt
                prompt = ISO_READINESS_PROMPT.format(
                    target_iso=target_iso.value,
                    primary_iso=mapping.primary_iso.value,
                    secondary_iso=", ".join([s.value for s in mapping.secondary_iso]),
                    grc_domains=", ".join([d.value for d in mapping.grc_strength]),
                    document_type=mapping.detected_document_type,
                    document_name=doc["filename"],
                    document_content=doc["content"][:20000]  # Limit to ~20k chars
                )
                
                # Call LLM with JSON response format enforcement
                response = await self.llm_provider.generate_completion(
                    prompt=prompt,
                    temperature=0.1,
                    max_tokens=16384,
                    response_format="json"  # Force JSON output
                )
                
                # Parse JSON response
                analysis_data = self._parse_json_response(response)
                
                # Parse nested objects
                analysis_data["compliant_areas"] = [
                    ComplianceEvidence(**item) for item in analysis_data.get("compliant_areas", [])
                ]
                analysis_data["partially_compliant_areas"] = [
                    ComplianceEvidence(**item) for item in analysis_data.get("partially_compliant_areas", [])
                ]
                analysis_data["missing_controls"] = [
                    ComplianceGap(**item) for item in analysis_data.get("missing_controls", [])
                ]
                
                # Add document info
                analysis_data["document_id"] = doc["document_id"]
                analysis_data["document_name"] = doc["filename"]
                
                # Create ComplianceAnalysisResult
                analysis = ComplianceAnalysisResult(**analysis_data)
                analyses.append(analysis)
                
                logger.info(
                    f"Analyzed {doc['filename']}: readiness score {analysis.readiness_score:.2f}",
                    extra={
                        "document": doc["filename"],
                        "readiness_score": analysis.readiness_score,
                        "compliant_count": len(analysis.compliant_areas),
                        "gaps_count": len(analysis.missing_controls)
                    }
                )
            
            except Exception as e:
                logger.error(f"Readiness analysis failed for {doc['filename']}: {e}", exc_info=True)
                # Create error result
                analyses.append(ComplianceAnalysisResult(
                    document_id=doc["document_id"],
                    document_name=doc["filename"],
                    target_iso=target_iso,
                    readiness_score=0.0,
                    executive_summary=f"Analysis failed: {str(e)}",
                    compliant_areas=[],
                    partially_compliant_areas=[],
                    missing_controls=[],
                    evidence_found=[],
                    remediation_recommendations=[],
                    priority_levels={},
                    limitations=f"Analysis could not be completed due to error: {str(e)}"
                ))
        
        return analyses
    
    def _consolidate_results(
        self,
        mappings: List[DocumentMapping],
        analyses: List[ComplianceAnalysisResult]
    ) -> ConsolidatedView:
        """
        Create consolidated view across multiple documents.
        
        Args:
            mappings: Document mappings
            analyses: Compliance analyses
        
        Returns:
            ConsolidatedView object
        """
        # Calculate average readiness
        scores = [a.readiness_score for a in analyses if a.readiness_score > 0]
        avg_readiness = sum(scores) / len(scores) if scores else 0.0
        
        # Find common gaps (controls mentioned in multiple documents)
        gap_counts: Dict[str, int] = {}
        for analysis in analyses:
            for gap in analysis.missing_controls:
                gap_counts[gap.control_id] = gap_counts.get(gap.control_id, 0) + 1
        
        common_gaps = [
            control_id for control_id, count in gap_counts.items()
            if count >= 2  # Appears in 2+ documents
        ]
        
        # Aggregate GRC domains by frequency
        domain_coverage: Dict[str, int] = {}
        for mapping in mappings:
            for domain in mapping.grc_strength:
                domain_coverage[domain.value] = domain_coverage.get(domain.value, 0) + 1
        
        # Identify strongest/weakest areas
        sorted_domains = sorted(domain_coverage.items(), key=lambda x: x[1], reverse=True)
        strongest_areas = [GRCDomain(d[0]) for d in sorted_domains[:3]] if sorted_domains else []
        weakest_areas = [GRCDomain(d[0]) for d in sorted_domains[-2:]] if len(sorted_domains) > 2 else []
        
        # Calculate coverage percentages
        total_docs = len(mappings)
        coverage_by_domain = {
            domain: (count / total_docs) * 100
            for domain, count in domain_coverage.items()
        }
        
        return ConsolidatedView(
            documents_analyzed=len(mappings),
            average_readiness=avg_readiness,
            common_gaps=common_gaps,
            strongest_areas=strongest_areas,
            weakest_areas=weakest_areas,
            coverage_by_domain=coverage_by_domain
        )
    
    def _parse_json_response(self, response: str) -> Dict[str, Any]:
        """
        Parse JSON from LLM response, handling markdown code blocks and extra text.
        
        Args:
            response: Raw LLM response
        
        Returns:
            Parsed JSON dict
        
        Raises:
            ValueError: If JSON cannot be parsed
        """
        original_response = response
        response = response.strip()
        
        # Try to extract JSON from markdown code blocks
        if response.startswith("```json"):
            response = response[7:]  # Remove ```json
        elif response.startswith("```"):
            response = response[3:]  # Remove ```
        
        if response.endswith("```"):
            response = response[:-3]  # Remove trailing ```
        
        response = response.strip()
        
        # If response still has extra text before JSON, try to find the JSON object/array
        if not response.startswith('{') and not response.startswith('['):
            # Look for first { or [ character
            json_start = -1
            for i, char in enumerate(response):
                if char in '{[':
                    json_start = i
                    break
            
            if json_start > 0:
                response = response[json_start:]
        
        # Similarly, if there's trailing text after JSON, try to find the end
        if response.startswith('{'):
            # Find matching closing brace
            brace_count = 0
            json_end = -1
            for i, char in enumerate(response):
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        json_end = i + 1
                        break
            
            if json_end > 0:
                response = response[:json_end]
        
        try:
            parsed = json.loads(response)
            return parsed
        except json.JSONDecodeError as e:
            logger.error(
                f"Failed to parse JSON response: {e}",
                extra={
                    "error_position": e.pos,
                    "error_line": e.lineno,
                    "error_col": e.colno,
                    "response_length": len(response),
                    "response_preview": response[:500] if len(response) > 500 else response
                }
            )
            # Log full response at ERROR level for immediate debugging
            logger.error(f"Full invalid JSON response:\n{original_response}")
            raise ValueError(f"Invalid JSON response from LLM at line {e.lineno}, col {e.colno}: {str(e)}")


# Global compliance service instance
compliance_service = ComplianceService()
