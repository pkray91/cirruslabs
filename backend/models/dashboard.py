"""
Pydantic models for dashboard metrics API.
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class ActivityItem(BaseModel):
    """A single activity log item."""
    type: str = Field(..., description="Activity type (e.g., 'document_upload', 'compliance_check')")
    message: str = Field(..., description="Human-readable activity message")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="Activity timestamp")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="Additional activity metadata")


class DepartmentCompliance(BaseModel):
    """Compliance metrics for a department."""
    department: str = Field(..., description="Department name")
    compliance_percentage: int = Field(..., ge=0, le=100, description="Compliance percentage")
    total_employees: int = Field(..., description="Total employees in department")
    compliant_employees: int = Field(..., description="Number of compliant employees")


class DashboardMetrics(BaseModel):
    """Dashboard metrics response model."""
    total_employees: int = Field(..., description="Total number of employees")
    total_policies: int = Field(..., description="Total number of active policies")
    compliance_score: int = Field(..., ge=0, le=100, description="Overall compliance score")
    ai_queries_today: int = Field(..., description="Number of AI queries processed today")
    recent_activity: List[ActivityItem] = Field(default=[], description="Recent system activities")
    compliance_by_department: List[DepartmentCompliance] = Field(
        default=[],
        description="Compliance breakdown by department"
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata (last_updated, data_sources, etc.)"
    )
