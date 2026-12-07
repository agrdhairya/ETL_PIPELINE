"""
Phase 0 - Sanity & Connectivity
Validates endpoints, MIME types, and content handling
"""

import logging
import json
from pathlib import Path
from typing import Tuple, Dict, Any
from enum import Enum

logger = logging.getLogger(__name__)


class MimeType(str, Enum):
    """Supported MIME types for upload."""
    PDF = "application/pdf"
    TEXT_PLAIN = "text/plain"
    TEXT_MARKDOWN = "text/markdown"
    TEXT_MARKDOWN_ALT = "text/x-markdown"
    TEXT_CSV = "text/csv"
    TEXT_HTML = "text/html"
    APPLICATION_JSON = "application/json"
    MULTIPART_FORM = "multipart/form-data"


class FileExtension(str, Enum):
    """Supported file extensions."""
    PDF = ".pdf"
    TXT = ".txt"
    MD = ".md"
    MARKDOWN = ".markdown"
    CSV = ".csv"
    HTML = ".html"
    HTM = ".htm"
    JSON = ".json"


# Mapping of extensions to MIME types
EXTENSION_TO_MIME = {
    ".pdf": MimeType.PDF,
    ".txt": MimeType.TEXT_PLAIN,
    ".md": MimeType.TEXT_MARKDOWN,
    ".markdown": MimeType.TEXT_MARKDOWN,
    ".csv": MimeType.TEXT_CSV,
    ".html": MimeType.TEXT_HTML,
    ".htm": MimeType.TEXT_HTML,
    ".json": MimeType.APPLICATION_JSON,
}

# Supported MIME types
SUPPORTED_MIME_TYPES = {
    MimeType.PDF,
    MimeType.TEXT_PLAIN,
    MimeType.TEXT_MARKDOWN,
    MimeType.TEXT_MARKDOWN_ALT,
    MimeType.TEXT_CSV,
    MimeType.TEXT_HTML,
    MimeType.APPLICATION_JSON,
}

# Magic bytes signatures for file validation
FILE_SIGNATURES = {
    "application/pdf": b"%PDF",
    "text/plain": None,  # No signature, accept any text
    "text/markdown": None,
    "text/csv": None,
    "application/json": None,  # Validated with the JSON parser below
}


class Phase0Validator:
    """Phase 0 - Sanity & Connectivity Validator"""

    @staticmethod
    def validate_mime_type(mime_type: str) -> Tuple[bool, str]:
        """
        Validate MIME type against supported types.
        
        Args:
            mime_type: MIME type string (e.g., 'application/pdf')
            
        Returns:
            Tuple of (is_valid, message)
        """
        if not mime_type:
            return False, "MIME type is empty"
        
        mime_type_lower = mime_type.lower().strip()
        
        # Check if MIME type is supported
        if mime_type_lower not in [m.value for m in SUPPORTED_MIME_TYPES]:
            supported = ", ".join([m.value for m in SUPPORTED_MIME_TYPES])
            return False, f"Unsupported MIME type '{mime_type}'. Supported: {supported}"
        
        logger.info(f"✓ MIME type validated: {mime_type_lower}")
        return True, f"MIME type '{mime_type_lower}' is valid"

    @staticmethod
    def validate_file_extension(filename: str) -> Tuple[bool, str]:
        """
        Validate file extension against supported extensions.
        
        Args:
            filename: Filename with extension
            
        Returns:
            Tuple of (is_valid, message)
        """
        if not filename:
            return False, "Filename is empty"
        
        ext = Path(filename).suffix.lower()

        if ext not in EXTENSION_TO_MIME:
            supported = ", ".join([e.value for e in FileExtension])
            return False, f"Unsupported file extension in '{filename}'. Supported: {supported}"
        
        logger.info(f"✓ File extension validated: {ext}")
        return True, f"File extension '{ext}' is valid"

    @staticmethod
    def validate_content_matches_mime(
        content: bytes,
        mime_type: str,
        filename: str
    ) -> Tuple[bool, str]:
        """
        Validate that file content matches the declared MIME type.
        
        Args:
            content: File content as bytes
            mime_type: Declared MIME type
            filename: Original filename
            
        Returns:
            Tuple of (is_valid, message)
        """
        if not content:
            return False, "File content is empty"
        
        mime_type_lower = mime_type.lower().strip()
        expected = EXTENSION_TO_MIME.get(Path(filename).suffix.lower())
        if expected and not (mime_type_lower == expected.value or
                             expected == MimeType.TEXT_MARKDOWN and mime_type_lower == MimeType.TEXT_MARKDOWN_ALT.value):
            return False, "File extension does not match MIME type"
        if mime_type_lower == MimeType.APPLICATION_JSON.value:
            try:
                json.loads(content.decode('utf-8-sig'))
            except (UnicodeDecodeError, ValueError):
                return False, "File is not valid UTF-8 JSON"
            return True, "JSON content validated"
        
        # Get file signature to validate
        signature = FILE_SIGNATURES.get(mime_type_lower)
        
        if signature is None:
            # No signature check needed (text files)
            logger.info(f"✓ Content accepted for {mime_type} (no signature validation)")
            return True, f"Content accepted for {mime_type}"
        
        # Check magic bytes
        if isinstance(signature, bytes):
            if content.startswith(signature):
                logger.info(f"✓ Content signature matched for {mime_type}")
                return True, f"Content signature validated for {mime_type}"
            else:
                return False, f"Content signature mismatch. Expected {mime_type} but got different file type"
        
        return True, f"Content validated for {mime_type}"

    @staticmethod
    def validate_file_size(content: bytes, max_size_mb: int = 10) -> Tuple[bool, str]:
        """
        Validate file size is within limits.
        
        Args:
            content: File content as bytes
            max_size_mb: Maximum file size in MB
            
        Returns:
            Tuple of (is_valid, message)
        """
        max_bytes = max_size_mb * 1_000_000
        size_mb = len(content) / 1_000_000
        
        if len(content) > max_bytes:
            return False, f"File size {size_mb:.2f}MB exceeds limit of {max_size_mb}MB"
        
        logger.info(f"✓ File size validated: {size_mb:.2f}MB (limit: {max_size_mb}MB)")
        return True, f"File size {size_mb:.2f}MB is within limits"

    @staticmethod
    def validate_upload_contract(
        source_id: str,
        filename: str,
        content: bytes,
        mime_type: str
    ) -> Dict[str, Any]:
        """
        Complete Phase 0 validation of upload contract.
        
        Args:
            source_id: Source identifier
            filename: Uploaded filename
            content: File content
            mime_type: MIME type
            
        Returns:
            Validation result dictionary
        """
        validation_results = {
            "contract_met": True,
            "validations": {},
            "errors": [],
            "warnings": [],
        }
        
        # 1. Validate MIME type
        mime_valid, mime_msg = Phase0Validator.validate_mime_type(mime_type)
        validation_results["validations"]["mime_type"] = {
            "valid": mime_valid,
            "message": mime_msg
        }
        if not mime_valid:
            validation_results["contract_met"] = False
            validation_results["errors"].append(mime_msg)
        
        # 2. Validate file extension
        ext_valid, ext_msg = Phase0Validator.validate_file_extension(filename)
        validation_results["validations"]["file_extension"] = {
            "valid": ext_valid,
            "message": ext_msg
        }
        if not ext_valid:
            validation_results["contract_met"] = False
            validation_results["errors"].append(ext_msg)
        
        # 3. Validate content
        content_valid, content_msg = Phase0Validator.validate_content_matches_mime(
            content, mime_type, filename
        )
        validation_results["validations"]["content_signature"] = {
            "valid": content_valid,
            "message": content_msg
        }
        if not content_valid:
            validation_results["contract_met"] = False
            validation_results["errors"].append(content_msg)
        
        # 4. Validate file size
        size_valid, size_msg = Phase0Validator.validate_file_size(content)
        validation_results["validations"]["file_size"] = {
            "valid": size_valid,
            "message": size_msg
        }
        if not size_valid:
            validation_results["contract_met"] = False
            validation_results["errors"].append(size_msg)
        
        # 5. Validate source_id
        if not source_id or len(source_id) > 100:
            validation_results["contract_met"] = False
            validation_results["errors"].append("Invalid source_id")
        else:
            validation_results["validations"]["source_id"] = {
                "valid": True,
                "message": f"Source ID '{source_id}' is valid"
            }
        
        logger.info(f"Phase 0 validation result: {validation_results}")
        return validation_results


class EndpointContract:
    """Defines API endpoint contracts"""
    
    @staticmethod
    def upload_contract() -> Dict[str, Any]:
        """Upload endpoint contract"""
        return {
            "endpoint": "/upload",
            "method": "POST",
            "request": {
                "content_type": "multipart/form-data",
                "parameters": {
                    "source_id": {
                        "type": "string",
                        "required": True,
                        "min_length": 1,
                        "max_length": 100,
                        "description": "Unique source identifier"
                    },
                    "file": {
                        "type": "file",
                        "required": True,
                        "accepted_mime_types": list(SUPPORTED_MIME_TYPES),
                        "max_size_mb": 10,
                        "description": "File to upload"
                    }
                }
            },
            "response": {
                "content_type": "application/json",
                "status_code": 200,
                "schema": {
                    "status": "string",
                    "source_id": "string",
                    "file_id": "string",
                    "schema_id": "string",
                    "sample_records": "array",
                    "parsed_fragments_summary": "object"
                }
            },
            "errors": {
                "400": "Invalid input (source_id, file extension, MIME type)",
                "413": "File too large (>10MB)",
                "415": "Unsupported media type",
                "500": "Server error"
            }
        }
    
    @staticmethod
    def get_contracts() -> Dict[str, Any]:
        """Get all endpoint contracts"""
        return {
            "upload": EndpointContract.upload_contract(),
        }


class HealthCheck:
    """Health check and connectivity validation"""
    
    @staticmethod
    def get_status() -> Dict[str, Any]:
        """Get system health status"""
        return {
            "status": "healthy",
            "phase": "Phase 0 - Sanity & Connectivity",
            "timestamp": str(__import__('datetime').datetime.utcnow().isoformat()),
            "mime_types_supported": list(SUPPORTED_MIME_TYPES),
            "extensions_supported": list(FileExtension),
            "max_upload_size_mb": 10,
        }
