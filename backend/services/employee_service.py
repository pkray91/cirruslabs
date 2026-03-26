"""
Employee management service - handles employee data and policy acknowledgments.
Reads employee data from Excel files stored in S3.
"""

import logging
import json
from datetime import datetime
from typing import List, Dict, Any, Optional
import pandas as pd
import io

from backend.config import settings
from backend.services.graph_service import get_boto3_client


logger = logging.getLogger(__name__)


class EmployeeService:
    """Service for managing employee data and policy acknowledgments."""
    
    def __init__(self):
        """Initialize employee service with in-memory storage."""
        # In-memory storage for development
        # In production, this would be DynamoDB or RDS
        self.employees: Dict[str, Dict[str, Any]] = {}
        self.acknowledgments: Dict[str, List[Dict[str, Any]]] = {}
        self.assignments: Dict[str, List[Dict[str, Any]]] = {}
        
        # Default S3 paths
        self.s3_bucket = "guardai-documents-v1"
        self.s3_employee_key = "employees/employees.xlsx"
    
    async def get_all_employees(self) -> List[Dict[str, Any]]:
        """
        Get all employees with calculated compliance scores.
        
        Returns:
            List of employee records
        """
        if not self.employees:
            # Return mock data if no real data loaded
            return self._get_mock_employees()
        
        result = []
        for emp_id, emp_data in self.employees.items():
            employee = emp_data.copy()
            
            # Calculate compliance percentage
            compliance = await self._calculate_compliance(emp_id)
            employee['compliance'] = compliance
            employee['id'] = employee.get('employee_id')
            
            result.append(employee)
        
        return result
    
    async def get_employee(self, employee_id: str) -> Optional[Dict[str, Any]]:
        """
        Get a specific employee with acknowledgments.
        
        Args:
            employee_id: Unique employee identifier
            
        Returns:
            Employee record with acknowledgments
        """
        if employee_id not in self.employees:
            return None
        
        employee = self.employees[employee_id].copy()
        employee['acknowledgments'] = self.acknowledgments.get(employee_id, [])
        employee['assignments'] = self.assignments.get(employee_id, [])
        employee['compliance'] = await self._calculate_compliance(employee_id)
        
        return employee
    
    async def sync_from_s3(self) -> Dict[str, Any]:
        """
        Sync employee data from Excel file in S3.
        
        Expected Excel structure:
        - Sheet: EMPLOYEES (employee master data)
        - Sheet: ACKNOWLEDGMENTS (policy acknowledgment records)
        - Sheet: POLICY_ASSIGNMENTS (optional - policy assignment records)
        
        Returns:
            Sync statistics
        """
        try:
            logger.info(f"Syncing employee data from S3: s3://{self.s3_bucket}/{self.s3_employee_key}")
            
            # Download Excel file from S3
            s3_client = get_boto3_client("s3")
            
            try:
                response = s3_client.get_object(
                    Bucket=self.s3_bucket,
                    Key=self.s3_employee_key
                )
                excel_content = response['Body'].read()
            except s3_client.exceptions.NoSuchKey:
                raise FileNotFoundError(
                    f"Employee Excel file not found at s3://{self.s3_bucket}/{self.s3_employee_key}"
                )
            
            # Read Excel file with pandas
            excel_file = pd.ExcelFile(io.BytesIO(excel_content))
            
            # Parse sheets
            employees_synced = 0
            acknowledgments_synced = 0
            assignments_synced = 0
            errors = []
            
            # Process EMPLOYEES sheet
            if 'EMPLOYEES' in excel_file.sheet_names:
                employees_synced = await self._process_employees_sheet(excel_file)
            else:
                errors.append("EMPLOYEES sheet not found in Excel file")
            
            # Process ACKNOWLEDGMENTS sheet
            if 'ACKNOWLEDGMENTS' in excel_file.sheet_names:
                acknowledgments_synced = await self._process_acknowledgments_sheet(excel_file)
            
            # Process POLICY_ASSIGNMENTS sheet (optional)
            if 'POLICY_ASSIGNMENTS' in excel_file.sheet_names:
                assignments_synced = await self._process_assignments_sheet(excel_file)
            
            logger.info(
                f"Sync completed: {employees_synced} employees, "
                f"{acknowledgments_synced} acknowledgments, "
                f"{assignments_synced} assignments"
            )
            
            return {
                "employees_synced": employees_synced,
                "acknowledgments_synced": acknowledgments_synced,
                "assignments_synced": assignments_synced,
                "errors": errors,
                "timestamp": datetime.utcnow().isoformat()
            }
            
        except FileNotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to sync from S3: {e}", exc_info=True)
            raise
    
    async def _process_employees_sheet(self, excel_file: pd.ExcelFile) -> int:
        """Process the EMPLOYEES sheet and update employee records."""
        df = excel_file.parse('EMPLOYEES')
        
        # Convert NaN to None
        df = df.where(pd.notna(df), None)
        
        count = 0
        for _, row in df.iterrows():
            try:
                employee_id = str(row.get('employee_id', '')).strip()
                if not employee_id:
                    continue
                
                # Format employee data
                employee_data = {
                    'employee_id': employee_id,
                    'first_name': str(row.get('first_name', '')).strip(),
                    'last_name': str(row.get('last_name', '')).strip(),
                    'name': f"{row.get('first_name', '')} {row.get('last_name', '')}".strip(),
                    'job_title': str(row.get('job_title', '')).strip(),
                    'role': str(row.get('job_title', '')).strip(),  # Alias for frontend
                    'dept': str(row.get('department', '')).strip(),
                    'department': str(row.get('department', '')).strip(),
                    'email': str(row.get('email', '')).strip(),
                    'status': str(row.get('status', 'Active')).strip(),
                    'hire_date': str(row.get('hire_date', '')) if row.get('hire_date') else None,
                    'manager_id': str(row.get('manager_id', '')) if row.get('manager_id') else None,
                    'location': str(row.get('location', '')) if row.get('location') else None,
                    'phone': str(row.get('phone', '')) if row.get('phone') else None,
                }
                
                self.employees[employee_id] = employee_data
                count += 1
                
            except Exception as e:
                logger.error(f"Failed to process employee row: {e}", exc_info=True)
                continue
        
        return count
    
    async def _process_acknowledgments_sheet(self, excel_file: pd.ExcelFile) -> int:
        """Process the ACKNOWLEDGMENTS sheet and update acknowledgment records."""
        df = excel_file.parse('ACKNOWLEDGMENTS')
        df = df.where(pd.notna(df), None)
        
        count = 0
        for _, row in df.iterrows():
            try:
                employee_id = str(row.get('employee_id', '')).strip()
                document_id = str(row.get('document_id', '')).strip()
                
                if not employee_id or not document_id:
                    continue
                
                acknowledgment = {
                    'acknowledgment_id': str(row.get('acknowledgment_id', f"ACK_{count}")),
                    'employee_id': employee_id,
                    'document_id': document_id,
                    'policy_name': str(row.get('policy_name', '')).strip(),
                    'acknowledged_date': str(row.get('acknowledged_date', '')) if row.get('acknowledged_date') else None,
                    'status': str(row.get('status', 'Pending')).strip(),
                    'acknowledgment_method': str(row.get('acknowledgment_method', 'Self-Service')).strip(),
                    'notes': str(row.get('notes', '')) if row.get('notes') else None,
                }
                
                if employee_id not in self.acknowledgments:
                    self.acknowledgments[employee_id] = []
                
                self.acknowledgments[employee_id].append(acknowledgment)
                count += 1
                
            except Exception as e:
                logger.error(f"Failed to process acknowledgment row: {e}", exc_info=True)
                continue
        
        return count
    
    async def _process_assignments_sheet(self, excel_file: pd.ExcelFile) -> int:
        """Process the POLICY_ASSIGNMENTS sheet and update assignment records."""
        df = excel_file.parse('POLICY_ASSIGNMENTS')
        df = df.where(pd.notna(df), None)
        
        count = 0
        for _, row in df.iterrows():
            try:
                employee_id = str(row.get('employee_id', '')).strip()
                document_id = str(row.get('document_id', '')).strip()
                
                if not employee_id or not document_id:
                    continue
                
                assignment = {
                    'assignment_id': str(row.get('assignment_id', f"ASSIGN_{count}")),
                    'employee_id': employee_id,
                    'document_id': document_id,
                    'policy_name': str(row.get('policy_name', '')).strip(),
                    'assigned_date': str(row.get('assigned_date', '')) if row.get('assigned_date') else None,
                    'due_date': str(row.get('due_date', '')) if row.get('due_date') else None,
                    'is_required': str(row.get('is_required', 'Yes')).strip(),
                    'priority': str(row.get('priority', 'Medium')).strip(),
                }
                
                if employee_id not in self.assignments:
                    self.assignments[employee_id] = []
                
                self.assignments[employee_id].append(assignment)
                count += 1
                
            except Exception as e:
                logger.error(f"Failed to process assignment row: {e}", exc_info=True)
                continue
        
        return count
    
    async def _calculate_compliance(self, employee_id: str) -> int:
        """
        Calculate compliance percentage for an employee.
        
        Args:
            employee_id: Employee identifier
            
        Returns:
            Compliance percentage (0-100)
        """
        assignments = self.assignments.get(employee_id, [])
        acknowledgments = self.acknowledgments.get(employee_id, [])
        
        if not assignments:
            # If no assignments, check acknowledgments
            if not acknowledgments:
                return 0
            
            # Count acknowledged vs total
            acknowledged_count = sum(
                1 for ack in acknowledgments 
                if ack.get('status') == 'Acknowledged'
            )
            total_count = len(acknowledgments)
        else:
            # Calculate based on required assignments
            required_assignments = [a for a in assignments if a.get('is_required') == 'Yes']
            if not required_assignments:
                return 100
            
            # Count how many required policies are acknowledged
            acknowledged_ids = {
                ack['document_id'] 
                for ack in acknowledgments 
                if ack.get('status') == 'Acknowledged'
            }
            
            acknowledged_count = sum(
                1 for assign in required_assignments 
                if assign['document_id'] in acknowledged_ids
            )
            total_count = len(required_assignments)
        
        if total_count == 0:
            return 100
        
        return int((acknowledged_count / total_count) * 100)
    
    async def acknowledge_policy(self, employee_id: str, document_id: str) -> Dict[str, Any]:
        """
        Record a policy acknowledgment.
        
        Args:
            employee_id: Employee identifier
            document_id: Document/policy identifier
            
        Returns:
            Acknowledgment record
        """
        acknowledgment = {
            'acknowledgment_id': f"ACK_{datetime.utcnow().timestamp()}",
            'employee_id': employee_id,
            'document_id': document_id,
            'acknowledged_date': datetime.utcnow().isoformat(),
            'status': 'Acknowledged',
            'acknowledgment_method': 'Self-Service',
        }
        
        if employee_id not in self.acknowledgments:
            self.acknowledgments[employee_id] = []
        
        self.acknowledgments[employee_id].append(acknowledgment)
        
        return acknowledgment
    
    async def get_employee_acknowledgments(self, employee_id: str) -> List[Dict[str, Any]]:
        """
        Get all acknowledgments for an employee.
        
        Args:
            employee_id: Employee identifier
            
        Returns:
            List of acknowledgments
        """
        return self.acknowledgments.get(employee_id, [])
    
    def _get_mock_employees(self) -> List[Dict[str, Any]]:
        """Return mock employee data for development."""
        return [
            {'id': 1, 'employee_id': 'EMP001', 'name': 'Sarah Kim', 'role': 'Software Engineer', 'dept': 'Engineering', 'email': 'sarah@guardai.com', 'status': 'Active', 'compliance': 97},
            {'id': 2, 'employee_id': 'EMP002', 'name': 'Marcus Johnson', 'role': 'Financial Analyst', 'dept': 'Finance', 'email': 'marcus@guardai.com', 'status': 'Active', 'compliance': 72},
            {'id': 3, 'employee_id': 'EMP003', 'name': 'Priya Nair', 'role': 'HR Manager', 'dept': 'HR', 'email': 'priya@guardai.com', 'status': 'Active', 'compliance': 95},
            {'id': 4, 'employee_id': 'EMP004', 'name': 'David Chen', 'role': 'Legal Counsel', 'dept': 'Legal', 'email': 'david@guardai.com', 'status': 'Active', 'compliance': 88},
            {'id': 5, 'employee_id': 'EMP005', 'name': 'Emma Taylor', 'role': 'Marketing Lead', 'dept': 'Marketing', 'email': 'emma@guardai.com', 'status': 'On Leave', 'compliance': 81},
            {'id': 6, 'employee_id': 'EMP006', 'name': 'James Parker', 'role': 'DevSecOps', 'dept': 'Engineering', 'email': 'james@guardai.com', 'status': 'Active', 'compliance': 99},
            {'id': 7, 'employee_id': 'EMP007', 'name': 'Linda Ortiz', 'role': 'Compliance Officer', 'dept': 'Legal', 'email': 'linda@guardai.com', 'status': 'Active', 'compliance': 100},
        ]
