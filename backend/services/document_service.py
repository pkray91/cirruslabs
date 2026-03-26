"""
S3 document storage service.
Handles upload, download, and deletion of documents.
"""

import logging
from datetime import datetime
import hashlib

from botocore.exceptions import ClientError

from backend.config import settings, get_boto3_client

logger = logging.getLogger(__name__)


class DocumentService:
    """S3 document storage service."""

    def __init__(self):
        self.s3_client = get_boto3_client("s3")
        self.bucket_name = settings.s3_bucket_name
        self.prefix = settings.s3_prefix

    def _get_s3_key(self, document_id: str, filename: str) -> str:
        """Generate S3 key for document."""
        return f"{self.prefix}{document_id}/{filename}"

    async def upload_document(
        self,
        document_id: str,
        filename: str,
        file_content: bytes,
        content_type: str,
    ) -> dict:
        """
        Upload document to S3.

        Args:
            document_id: Unique document identifier
            filename: Original filename
            file_content: Binary file content
            content_type: MIME type

        Returns:
            Dict with s3_key, s3_bucket, file_size, checksum
        """
        try:
            s3_key = self._get_s3_key(document_id, filename)
            file_size = len(file_content)
            checksum = hashlib.md5(file_content).hexdigest()
            import boto3

            caller = boto3.client("sts").get_caller_identity()
            logger.error(f"AWS caller identity: {caller}")
            logger.error(f"S3 bucket name: {self.bucket_name}, S3 key: {s3_key}")

            self.s3_client.put_object(
                Bucket=self.bucket_name,
                Key=s3_key,
                Body=file_content,
                ContentType=content_type,
                Metadata={
                    "document-id": document_id,
                    "document-filename": filename,
                    "checksum": checksum,
                    "uploaded-at": datetime.utcnow().isoformat(),
                },
            )

            logger.info(
                "Uploaded document to S3",
                extra={
                    "document_id": document_id,
                    "document_filename": filename,
                    "s3_key": s3_key,
                    "file_size": file_size,
                },
            )

            return {
                "s3_key": s3_key,
                "s3_bucket": self.bucket_name,
                "file_size": file_size,
                "checksum": checksum,
            }

        except ClientError as e:
            logger.error(f"S3 upload failed: {e}", exc_info=True)
            raise

    async def download_document(
        self,
        document_id: str,
        filename: str,
    ) -> bytes:
        """Download document from S3."""
        try:
            s3_key = self._get_s3_key(document_id, filename)

            response = self.s3_client.get_object(
                Bucket=self.bucket_name,
                Key=s3_key,
            )

            content = response["Body"].read()
            logger.info(f"Downloaded document from S3: {s3_key}")
            return content

        except ClientError as e:
            logger.error(f"S3 download failed: {e}", exc_info=True)
            raise

    async def delete_document(
        self,
        document_id: str,
        filename: str,
    ) -> bool:
        """Delete document from S3."""
        try:
            s3_key = self._get_s3_key(document_id, filename)

            self.s3_client.delete_object(
                Bucket=self.bucket_name,
                Key=s3_key,
            )

            logger.info(f"Deleted document from S3: {s3_key}")
            return True

        except ClientError as e:
            logger.error(f"S3 deletion failed: {e}", exc_info=True)
            return False

    async def document_exists(
        self,
        document_id: str,
        filename: str,
    ) -> bool:
        """Check if document exists in S3."""
        try:
            s3_key = self._get_s3_key(document_id, filename)
            self.s3_client.head_object(
                Bucket=self.bucket_name,
                Key=s3_key,
            )
            return True
        except ClientError:
            return False


# Global document service instance
document_service = DocumentService()
