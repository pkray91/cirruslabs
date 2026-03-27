"""
Employee management API endpoints.
"""

import logging
from fastapi import APIRouter, HTTPException
from typing import List

from backend.models.dashboard import DashboardMetrics
from backend.services.employee_service import EmployeeService


logger = logging.getLogger(__name__)
router = APIRouter(tags=["employees"])

# Initialize employee service
employee_service = EmployeeService()


@router.get("/")
async def list_employees():
    """
    Get list of all employees.
    
    Returns:
        List of employee records with compliance data
    """
    try:
        employees = await employee_service.get_all_employees()
        return {
            "employees": employees,
            "total": len(employees)
        }
    except Exception as e:
        logger.error(f"Failed to list employees: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{employee_id}")
async def get_employee(employee_id: str):
    """
    Get details for a specific employee.
    
    Args:
        employee_id: Unique employee identifier
        
    Returns:
        Employee details with acknowledgment records
    """
    try:
        employee = await employee_service.get_employee(employee_id)
        if not employee:
            raise HTTPException(status_code=404, detail=f"Employee {employee_id} not found")
        return employee
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get employee {employee_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/sync-from-s3")
async def sync_employees_from_s3():
    """
    Sync employee data from Excel file stored in S3.
    
    Expected S3 structure:
    - s3://guardai-documents-v1/employees/employees.xlsx
    
    Excel should contain sheets:
    - EMPLOYEES: Employee master data
    - ACKNOWLEDGMENTS: Policy acknowledgment records
    - POLICY_ASSIGNMENTS: Policy assignment records (optional)
    
    Returns:
        Sync statistics (employees synced, acknowledgments synced, etc.)
    """
    try:
        result = await employee_service.sync_from_s3()
        return {
            "status": "success",
            "employees_synced": result.get("employees_synced", 0),
            "acknowledgments_synced": result.get("acknowledgments_synced", 0),
            "assignments_synced": result.get("assignments_synced", 0),
            "errors": result.get("errors", []),
            "timestamp": result.get("timestamp")
        }
    except FileNotFoundError as e:
        logger.error(f"Excel file not found in S3: {e}")
        raise HTTPException(
            status_code=404, 
            detail="Employee Excel file not found in S3. Please upload employees.xlsx to s3://guardai-documents-v1/employees/"
        )
    except Exception as e:
        logger.error(f"Failed to sync employees from S3: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{employee_id}/acknowledge/{document_id}")
async def acknowledge_policy(employee_id: str, document_id: str):
    """
    Record a policy acknowledgment for an employee.
    
    Args:
        employee_id: Employee identifier
        document_id: Document/policy identifier
        
    Returns:
        Updated acknowledgment record
    """
    try:
        result = await employee_service.acknowledge_policy(employee_id, document_id)
        return result
    except Exception as e:
        logger.error(f"Failed to record acknowledgment: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{employee_id}/acknowledgments")
async def get_employee_acknowledgments(employee_id: str):
    """
    Get all acknowledgments for a specific employee.
    
    Args:
        employee_id: Unique employee identifier
        
    Returns:
        List of policy acknowledgments
    """
    try:
        acknowledgments = await employee_service.get_employee_acknowledgments(employee_id)
        return {
            "employee_id": employee_id,
            "acknowledgments": acknowledgments,
            "total": len(acknowledgments)
        }
    except Exception as e:
        logger.error(f"Failed to get acknowledgments for {employee_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
