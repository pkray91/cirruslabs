"""
Dashboard service for aggregating system metrics.
"""

import logging
from typing import List
from datetime import datetime, timedelta

from backend.models.dashboard import (
    DashboardMetrics,
    ActivityItem,
    DepartmentCompliance
)
from backend.services.employee_service import EmployeeService
from backend.storage.session_store import session_store


logger = logging.getLogger(__name__)


class DashboardService:
    """Service for generating dashboard metrics."""
    
    def __init__(self):
        # Initialize employee service
        self.employee_service = EmployeeService()
        
        # Mock employee data matching frontend structure
        # In production, this would come from a database or HR system
        self.employees_data = [
            {'name': 'Sarah Kim', 'dept': 'Engineering', 'compliance': 97},
            {'name': 'Marcus Johnson', 'dept': 'Finance', 'compliance': 72},
            {'name': 'Priya Nair', 'dept': 'HR', 'compliance': 95},
            {'name': 'David Chen', 'dept': 'Legal', 'compliance': 88},
            {'name': 'Emma Taylor', 'dept': 'Marketing', 'compliance': 81},
            {'name': 'James Parker', 'dept': 'Engineering', 'compliance': 99},
            {'name': 'Linda Ortiz', 'dept': 'Legal', 'compliance': 100},
        ]
    
    async def get_dashboard_metrics(self, document_count: int = 0) -> DashboardMetrics:
        """
        Generate dashboard metrics.
        
        Args:
            document_count: Number of documents in the system (from graph service)
        
        Returns:
            DashboardMetrics with aggregated data
        """
        try:
            # Try to get real employee data from EmployeeService
            real_employees = await self.employee_service.get_all_employees()
            
            # Use real employee data if available, otherwise use mock data
            if real_employees and len(real_employees) > 0 and real_employees[0].get('employee_id'):
                # Real employees loaded from S3
                employees_data = real_employees
                data_source = 'employee_service_s3'
            else:
                # Fall back to mock data
                employees_data = self.employees_data
                data_source = 'mock_employee_data'
            
            # Calculate compliance by department
            compliance_by_dept = self._calculate_department_compliance_from_list(employees_data)
            
            # Calculate overall compliance score
            total_compliance = sum(emp.get('compliance', 0) for emp in employees_data)
            avg_compliance = int(total_compliance / len(employees_data)) if employees_data else 0
            
            # Get real AI query count from session store
            ai_queries_today = await self._get_ai_queries_today()
            
            # Generate recent activity
            recent_activity = self._generate_recent_activity(document_count, ai_queries_today)
            
            return DashboardMetrics(
                total_employees=len(employees_data),
                total_policies=document_count,
                compliance_score=avg_compliance,
                ai_queries_today=ai_queries_today,
                recent_activity=recent_activity,
                compliance_by_department=compliance_by_dept,
                metadata={
                    'last_updated': datetime.utcnow().isoformat(),
                    'data_sources': ['document_service', data_source]
                }
            )
        
        except Exception as e:
            logger.error(f"Failed to generate dashboard metrics: {e}", exc_info=True)
            # Return empty metrics on error
            return DashboardMetrics(
                total_employees=0,
                total_policies=0,
                compliance_score=0,
                ai_queries_today=0,
                recent_activity=[],
                compliance_by_department=[],
                metadata={'error': str(e)}
            )
    
    def _calculate_department_compliance(self) -> List[DepartmentCompliance]:
        """Calculate compliance metrics by department (using mock data)."""
        return self._calculate_department_compliance_from_list(self.employees_data)
    
    def _calculate_department_compliance_from_list(self, employees: List[dict]) -> List[DepartmentCompliance]:
        """Calculate compliance metrics by department from any employee list."""
        dept_data = {}
        
        for emp in employees:
            dept = emp.get('dept') or emp.get('department', 'Unknown')
            if dept not in dept_data:
                dept_data[dept] = {'total': 0, 'compliant': 0}
            
            dept_data[dept]['total'] += 1
            if emp.get('compliance', 0) >= 90:
                dept_data[dept]['compliant'] += 1
        
        result = []
        for dept, data in dept_data.items():
            compliance_pct = int((data['compliant'] / data['total']) * 100) if data['total'] > 0 else 0
            result.append(DepartmentCompliance(
                department=dept,
                compliance_percentage=compliance_pct,
                total_employees=data['total'],
                compliant_employees=data['compliant']
            ))
        
        # Sort by compliance percentage descending
        result.sort(key=lambda x: x.compliance_percentage, reverse=True)
        return result
    
    async def _get_ai_queries_today(self) -> int:
        """Get the count of AI queries made today from active sessions."""
        try:
            # Get all active sessions from Redis
            session_keys = await session_store.get_all_session_keys()
            
            today = datetime.utcnow().date()
            queries_today = 0
            
            for session_key in session_keys:
                session_data = await session_store.get_session(session_key)
                if session_data:
                    # Count messages from today
                    messages = session_data.get('messages', [])
                    for msg in messages:
                        if 'timestamp' in msg:
                            try:
                                msg_date = datetime.fromisoformat(msg['timestamp'].replace('Z', '+00:00')).date()
                                if msg_date == today:
                                    queries_today += 1
                            except:
                                pass
            
            return queries_today
        except Exception as e:
            logger.warning(f"Failed to get AI query count: {e}")
            # Fall back to counting session keys as a rough estimate
            try:
                session_keys = await session_store.get_all_session_keys()
                return len(session_keys) if session_keys else 0
            except:
                return 0
    
    def _generate_recent_activity(self, document_count: int, ai_queries: int = 0) -> List[ActivityItem]:
        """Generate recent activity items."""
        now = datetime.utcnow()
        
        activities = []
        
        # Add AI queries activity if there are any
        if ai_queries > 0:
            activities.append(ActivityItem(
                type='ai_query',
                message=f'AI Assistant resolved {ai_queries} queries today',
                timestamp=now - timedelta(minutes=5)
            ))
        
        # Check if employees have been synced from S3
        if self.employee_service.employees:
            emp_count = len(self.employee_service.employees)
            activities.insert(0, ActivityItem(
                type='sync',
                message=f'{emp_count} employees synced from S3',
                timestamp=now - timedelta(minutes=2)
            ))
        
        if document_count > 0:
            activities.insert(0, ActivityItem(
                type='policy_status',
                message=f'{document_count} policies active in system',
                timestamp=now - timedelta(minutes=1)
            ))
        
        return activities[:5]  # Return only the 5 most recent


# Singleton instance
dashboard_service = DashboardService()
