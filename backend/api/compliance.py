"""
ISO compliance readiness analysis API endpoints.
"""

import logging
from typing import List

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from backend.models.compliance import (
    ComplianceRequest,
    ComplianceResponse,
    ISOStandard,
    ISOStandardInfo,
    GRCDomain
)
from backend.services.compliance_service import compliance_service


logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/analyze", response_model=ComplianceResponse, status_code=status.HTTP_200_OK)
async def analyze_compliance(request: ComplianceRequest):
    """
    Analyze ISO compliance readiness for one or more policy documents.
    
    **Two-Phase Analysis:**
    1. **Document Mapping**: Classifies each document to relevant ISO standards and GRC domains
    2. **Compliance Readiness**: Analyzes against target ISO standard with evidence-based findings
    
    **Process:**
    - Retrieves documents from S3 using document_ids
    - Extracts text from PDF/DOCX/TXT files
    - Maps each document to primary/secondary ISO standards
    - Analyzes compliance readiness with Claude 3.5 Sonnet
    - Returns structured report with gaps, evidence, and remediation
    
    **Supports:**
    - Single document analysis
    - Multi-document batch analysis with consolidated view
    
    **Returns:**
    - Document mappings (primary ISO, secondary ISO, GRC domains)
    - Per-document compliance analysis (readiness score, gaps, evidence)
    - Consolidated view (for multi-doc requests)
    
    **Example Request:**
    ```json
    {
      "document_ids": ["abc123", "def456"],
      "target_iso": "ISO27001",
      "include_mapping": true,
      "include_consolidated": true
    }
    ```
    
    **Note:** `target_iso` is optional. If not provided, the system will automatically
    map documents to the most relevant ISO standard based on content analysis.
    """
    try:
        target_str = request.target_iso.value if request.target_iso else "auto-map"
        logger.info(
            f"Compliance analysis request: {len(request.document_ids)} documents, target: {target_str}"
        )
        
        result = await compliance_service.analyze_compliance(
            document_ids=request.document_ids,
            target_iso=request.target_iso,
            include_mapping=request.include_mapping,
            include_consolidated=request.include_consolidated
        )
        
        return result
    
    except FileNotFoundError as e:
        logger.error(f"Document not found: {e}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    
    except ValueError as e:
        logger.error(f"Invalid request: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    
    except Exception as e:
        logger.error(f"Compliance analysis failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Compliance analysis failed: {str(e)}"
        )


@router.get("/standards", response_model=List[ISOStandardInfo], status_code=status.HTTP_200_OK)
async def list_iso_standards():
    """
    List all supported ISO standards for compliance analysis.
    
    Returns information about each standard including:
    - Standard identifier (e.g., ISO27001)
    - Full name
    - Description
    - Primary GRC domains
    """
    standards = [
        ISOStandardInfo(
            standard=ISOStandard.ISO27001,
            full_name="ISO/IEC 27001:2022",
            description="Information security management systems - Requirements",
            primary_domains=[
                GRCDomain.GOVERNANCE,
                GRCDomain.RISK_MANAGEMENT,
                GRCDomain.TECHNICAL_SECURITY
            ]
        ),
        ISOStandardInfo(
            standard=ISOStandard.ISO27002,
            full_name="ISO/IEC 27002:2022",
            description="Information security controls - Code of practice",
            primary_domains=[
                GRCDomain.TECHNICAL_SECURITY,
                GRCDomain.OPERATIONAL_SECURITY
            ]
        ),
        ISOStandardInfo(
            standard=ISOStandard.ISO27017,
            full_name="ISO/IEC 27017:2015",
            description="Cloud services information security controls",
            primary_domains=[
                GRCDomain.TECHNICAL_SECURITY,
                GRCDomain.OPERATIONAL_SECURITY
            ]
        ),
        ISOStandardInfo(
            standard=ISOStandard.ISO27018,
            full_name="ISO/IEC 27018:2019",
            description="Cloud privacy protection - Code of practice",
            primary_domains=[
                GRCDomain.PRIVACY,
                GRCDomain.TECHNICAL_SECURITY
            ]
        ),
        ISOStandardInfo(
            standard=ISOStandard.ISO27701,
            full_name="ISO/IEC 27701:2019",
            description="Privacy information management systems - Requirements",
            primary_domains=[
                GRCDomain.PRIVACY,
                GRCDomain.GOVERNANCE,
                GRCDomain.COMPLIANCE
            ]
        ),
        ISOStandardInfo(
            standard=ISOStandard.ISO22301,
            full_name="ISO 22301:2019",
            description="Business continuity management systems - Requirements",
            primary_domains=[
                GRCDomain.BUSINESS_CONTINUITY,
                GRCDomain.RISK_MANAGEMENT
            ]
        ),
        ISOStandardInfo(
            standard=ISOStandard.ISO20000,
            full_name="ISO/IEC 20000-1:2018",
            description="IT service management systems - Requirements",
            primary_domains=[
                GRCDomain.OPERATIONAL_SECURITY,
                GRCDomain.GOVERNANCE
            ]
        ),
        ISOStandardInfo(
            standard=ISOStandard.ISO37301,
            full_name="ISO 37301:2021",
            description="Compliance management systems - Requirements",
            primary_domains=[
                GRCDomain.COMPLIANCE,
                GRCDomain.GOVERNANCE,
                GRCDomain.RISK_MANAGEMENT
            ]
        ),
        ISOStandardInfo(
            standard=ISOStandard.ISO42001,
            full_name="ISO/IEC 42001:2023",
            description="AI management systems - Requirements",
            primary_domains=[
                GRCDomain.AI_GOVERNANCE,
                GRCDomain.RISK_MANAGEMENT,
                GRCDomain.GOVERNANCE
            ]
        ),
        ISOStandardInfo(
            standard=ISOStandard.ISO45001,
            full_name="ISO 45001:2018",
            description="Occupational health and safety management systems - Requirements",
            primary_domains=[
                GRCDomain.HUMAN_RESOURCES,
                GRCDomain.RISK_MANAGEMENT
            ]
        )
    ]
    
    return standards


@router.get("/health", status_code=status.HTTP_200_OK)
async def compliance_health():
    """
    Health check for compliance analysis service.
    
    Verifies that Bedrock provider is configured and available.
    """
    try:
        if not compliance_service.llm_provider:
            return {
                "status": "unavailable",
                "message": "Bedrock provider not configured",
                "provider": None
            }
        
        return {
            "status": "healthy",
            "message": "Compliance service operational",
            "provider": compliance_service.llm_provider.get_provider_name()
        }
    
    except Exception as e:
        logger.error(f"Compliance health check failed: {e}", exc_info=True)
        return {
            "status": "unhealthy",
            "message": str(e),
            "provider": None
        }
