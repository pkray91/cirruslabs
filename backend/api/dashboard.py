"""
Dashboard metrics API endpoints.
"""

import logging
from fastapi import APIRouter, HTTPException, status

from backend.models.dashboard import DashboardMetrics
from backend.services.dashboard_service import dashboard_service
from backend.services.graph_service import graph_service


logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/metrics", response_model=DashboardMetrics, status_code=status.HTTP_200_OK)
async def get_dashboard_metrics():
    """
    Get aggregated dashboard metrics.
    
    Returns:
        - Total employees
        - Total active policies (document count from Neptune)
        - Overall compliance score
        - AI queries processed today
        - Recent system activity
        - Compliance breakdown by department
    
    This endpoint aggregates data from multiple sources to provide
    a comprehensive view for the admin dashboard.
    """
    try:
        # Get document count from Neptune
        try:
            summary = await graph_service.get_graph_summary()
            document_count = summary.get('document_count', 0)
        except Exception as e:
            logger.warning(f"Could not fetch document count from Neptune: {e}")
            document_count = 0
        
        # Generate metrics
        metrics = await dashboard_service.get_dashboard_metrics(document_count)
        
        return metrics
    
    except Exception as e:
        logger.error(f"Dashboard metrics endpoint error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve dashboard metrics: {str(e)}"
        )
