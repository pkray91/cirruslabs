"""
Pydantic models for ISO compliance readiness analysis.
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field
from enum import Enum


class ISOStandard(str, Enum):
    """Supported ISO standards for compliance analysis."""
    ISO27001 = "ISO27001"
    ISO27002 = "ISO27002"
    ISO27017 = "ISO27017"
    ISO27018 = "ISO27018"
    ISO27701 = "ISO27701"
    ISO22301 = "ISO22301"
    ISO20000 = "ISO20000"
    ISO37301 = "ISO37301"
    ISO42001 = "ISO42001"
    ISO45001 = "ISO45001"


class GRCDomain(str, Enum):
    """GRC (Governance, Risk, Compliance) domain categories."""
    GOVERNANCE = "Governance"
    RISK_MANAGEMENT = "Risk Management"
    COMPLIANCE = "Compliance"
    PRIVACY = "Privacy"
    TECHNICAL_SECURITY = "Technical Security"
    OPERATIONAL_SECURITY = "Operational Security"
    HUMAN_RESOURCES = "Human Resources"
    PHYSICAL_SECURITY = "Physical Security"
    AI_GOVERNANCE = "AI Governance"
    BUSINESS_CONTINUITY = "Business Continuity"


class DocumentMapping(BaseModel):
    """Document-to-ISO mapping result from analysis phase 1."""
    document_name: str = Field(..., description="Original document filename")
    detected_document_type: str = Field(..., description="Classified document type (e.g., AI Policy, Laptop Policy)")
    policy_domain: str = Field(..., description="Primary policy domain")
    primary_iso: ISOStandard = Field(..., description="Primary ISO standard this document maps to")
    secondary_iso: List[ISOStandard] = Field(
        default=[],
        description="Secondary/related ISO standards"
    )
    grc_strength: List[GRCDomain] = Field(
        default=[],
        description="GRC domains this document addresses"
    )
    mapping_confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Confidence score for this mapping (0.0-1.0)"
    )
    mapping_rationale: str = Field(
        ...,
        description="Explanation for why this document maps to these standards"
    )


class ComplianceEvidence(BaseModel):
    """Evidence of compliance from document."""
    control_id: str = Field(..., description="ISO control identifier (e.g., A.5.1)")
    control_title: str = Field(..., description="Control title")
    evidence_text: str = Field(..., description="Verbatim quote from document")
    document_section: Optional[str] = Field(None, description="Section/clause reference")
    page_number: Optional[int] = Field(None, description="Page number if available")


class ComplianceGap(BaseModel):
    """Identified compliance gap or missing control."""
    control_id: str = Field(..., description="ISO control identifier")
    control_title: str = Field(..., description="Control title")
    severity: str = Field(
        ...,
        description="Gap severity: high, medium, low"
    )
    gap_description: str = Field(..., description="Description of the gap")
    remediation: str = Field(..., description="Recommended remediation action")
    priority: str = Field(
        default="medium",
        description="Implementation priority: critical, high, medium, low"
    )


class ComplianceAnalysisResult(BaseModel):
    """Detailed compliance readiness analysis result."""
    document_id: str = Field(..., description="Document identifier")
    document_name: str = Field(..., description="Document filename")
    target_iso: ISOStandard = Field(..., description="Target ISO standard analyzed")
    readiness_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Overall readiness score (0.0-1.0)"
    )
    executive_summary: str = Field(
        ...,
        description="High-level executive summary of readiness"
    )
    compliant_areas: List[ComplianceEvidence] = Field(
        default=[],
        description="Controls that are fully compliant with evidence"
    )
    partially_compliant_areas: List[ComplianceEvidence] = Field(
        default=[],
        description="Controls with partial compliance"
    )
    missing_controls: List[ComplianceGap] = Field(
        default=[],
        description="Controls that are missing or have significant gaps"
    )
    evidence_found: List[str] = Field(
        default=[],
        description="Summary of evidence types found in document"
    )
    remediation_recommendations: List[str] = Field(
        default=[],
        description="Prioritized list of remediation recommendations"
    )
    priority_levels: Dict[str, int] = Field(
        default={},
        description="Count of gaps by priority level"
    )
    limitations: str = Field(
        ...,
        description="Limitations and caveats of this analysis"
    )


class ConsolidatedView(BaseModel):
    """Consolidated view across multiple documents."""
    documents_analyzed: int = Field(..., description="Number of documents in analysis")
    average_readiness: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Average readiness score across all documents"
    )
    common_gaps: List[str] = Field(
        default=[],
        description="Control IDs that appear as gaps across multiple documents"
    )
    strongest_areas: List[GRCDomain] = Field(
        default=[],
        description="GRC domains with strongest coverage"
    )
    weakest_areas: List[GRCDomain] = Field(
        default=[],
        description="GRC domains with weakest coverage"
    )
    coverage_by_domain: Dict[str, float] = Field(
        default={},
        description="Coverage percentage by GRC domain"
    )


class ComplianceRequest(BaseModel):
    """Request for ISO compliance analysis."""
    document_ids: List[str] = Field(
        ...,
        min_length=1,
        description="List of document IDs to analyze (from S3)"
    )
    target_iso: Optional[ISOStandard] = Field(
        None,
        description="Target ISO standard to analyze against (optional - will use automapped primary_iso if not provided)"
    )
    include_mapping: bool = Field(
        default=True,
        description="Include document mapping phase in response"
    )
    include_consolidated: bool = Field(
        default=True,
        description="Include consolidated multi-document view"
    )


class ComplianceResponse(BaseModel):
    """Response from ISO compliance analysis."""
    request_id: str = Field(..., description="Unique request identifier")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    target_iso: Optional[ISOStandard] = Field(None, description="Target ISO standard analyzed (None if automapped)")
    mappings: List[DocumentMapping] = Field(
        default=[],
        description="Document mappings (if include_mapping=True)"
    )
    analyses: List[ComplianceAnalysisResult] = Field(
        default=[],
        description="Per-document compliance analysis results"
    )
    consolidated_view: Optional[ConsolidatedView] = Field(
        None,
        description="Consolidated view (if include_consolidated=True and multiple docs)"
    )
    metadata: Dict[str, Any] = Field(
        default={},
        description="Additional metadata (execution time, documents processed, etc.)"
    )


class ISOStandardInfo(BaseModel):
    """Information about a supported ISO standard."""
    standard: ISOStandard
    full_name: str
    description: str
    primary_domains: List[GRCDomain]
