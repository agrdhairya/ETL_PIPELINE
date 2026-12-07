"""
Phase 1 - Ingest & Parse Tests
Actual fragment detection, extraction, and parsing metrics
"""

import json
import re
import logging
from typing import Dict, List, Any, Tuple, Optional
from dataclasses import dataclass, asdict
from enum import Enum

logger = logging.getLogger(__name__)


class FragmentType(str, Enum):
    """Fragment types detected in documents"""
    JSON = "json_fragment"
    HTML_TABLE = "html_table"
    CSV = "csv_fragment"
    KEY_VALUE = "key_value_pair"
    TEXT_BLOCK = "text_block"


@dataclass
class Fragment:
    """Represents a detected fragment with location info"""
    type: FragmentType
    content: str
    start_offset: int
    end_offset: int
    line_number: int
    confidence: float
    metadata: Dict[str, Any]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": self.type.value,
            "content": self.content,
            "start_offset": self.start_offset,
            "end_offset": self.end_offset,
            "line_number": self.line_number,
            "confidence": self.confidence,
            "content_length": len(self.content),
            "metadata": self.metadata,
        }


class FragmentExtractor:
    """Extracts various fragment types from text content"""
    
    # JSON pattern: {...}
    JSON_PATTERN = re.compile(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', re.MULTILINE | re.DOTALL)
    
    # HTML table pattern: <table>...</table>
    HTML_TABLE_PATTERN = re.compile(r'<table[^>]*>.*?</table>', re.IGNORECASE | re.DOTALL)
    
    # CSV pattern: lines with comma-separated values
    CSV_PATTERN = re.compile(r'^[^,\n]+(?:,[^,\n]+)+$', re.MULTILINE)
    
    # Key-value pattern: key: value or key=value
    KV_PATTERN = re.compile(r'^[\w\-]+\s*[:=]\s*.+$', re.MULTILINE)
    
    @staticmethod
    def extract_json_fragments(text: str) -> List[Fragment]:
        """Extract JSON objects from text"""
        fragments = []
        
        for match in FragmentExtractor.JSON_PATTERN.finditer(text):
            content = match.group()
            try:
                # Validate it's valid JSON
                json.loads(content)
                confidence = 0.95
            except json.JSONDecodeError:
                confidence = 0.5  # Lower confidence for invalid JSON
            
            start_offset = match.start()
            end_offset = match.end()
            line_number = text[:start_offset].count('\n') + 1
            
            fragment = Fragment(
                type=FragmentType.JSON,
                content=content,
                start_offset=start_offset,
                end_offset=end_offset,
                line_number=line_number,
                confidence=confidence,
                metadata={"pattern": "json_object"}
            )
            fragments.append(fragment)
        
        logger.info(f"Extracted {len(fragments)} JSON fragments")
        return fragments
    
    @staticmethod
    def extract_html_tables(text: str) -> List[Fragment]:
        """Extract HTML tables from text"""
        fragments = []
        
        for match in FragmentExtractor.HTML_TABLE_PATTERN.finditer(text):
            content = match.group()
            start_offset = match.start()
            end_offset = match.end()
            line_number = text[:start_offset].count('\n') + 1
            
            # Count rows and columns
            row_count = len(re.findall(r'<tr[^>]*>', content, re.IGNORECASE))
            col_count = len(re.findall(r'<td[^>]*>|<th[^>]*>', content, re.IGNORECASE)) // max(row_count, 1)
            
            fragment = Fragment(
                type=FragmentType.HTML_TABLE,
                content=content,
                start_offset=start_offset,
                end_offset=end_offset,
                line_number=line_number,
                confidence=0.9,
                metadata={"rows": row_count, "columns": col_count}
            )
            fragments.append(fragment)
        
        logger.info(f"Extracted {len(fragments)} HTML tables")
        return fragments
    
    @staticmethod
    def extract_csv_fragments(text: str) -> List[Fragment]:
        """Extract CSV-like content from text"""
        fragments = []
        lines = text.split('\n')
        
        csv_block_start = None
        csv_lines = []
        
        for idx, line in enumerate(lines):
            if FragmentExtractor.CSV_PATTERN.match(line.strip()):
                if csv_block_start is None:
                    csv_block_start = idx
                csv_lines.append(line)
            elif csv_block_start is not None:
                # End of CSV block
                content = '\n'.join(csv_lines)
                start_offset = sum(len(l) + 1 for l in lines[:csv_block_start])
                end_offset = start_offset + len(content)
                
                fragment = Fragment(
                    type=FragmentType.CSV,
                    content=content,
                    start_offset=start_offset,
                    end_offset=end_offset,
                    line_number=csv_block_start + 1,
                    confidence=0.85,
                    metadata={"row_count": len(csv_lines)}
                )
                fragments.append(fragment)
                
                csv_block_start = None
                csv_lines = []
        
        # Handle last block
        if csv_block_start is not None:
            content = '\n'.join(csv_lines)
            start_offset = sum(len(l) + 1 for l in lines[:csv_block_start])
            end_offset = start_offset + len(content)
            
            fragment = Fragment(
                type=FragmentType.CSV,
                content=content,
                start_offset=start_offset,
                end_offset=end_offset,
                line_number=csv_block_start + 1,
                confidence=0.85,
                metadata={"row_count": len(csv_lines)}
            )
            fragments.append(fragment)
        
        logger.info(f"Extracted {len(fragments)} CSV fragments")
        return fragments
    
    @staticmethod
    def extract_kv_pairs(text: str) -> List[Fragment]:
        """Extract key-value pairs from text"""
        fragments = []
        
        for match in FragmentExtractor.KV_PATTERN.finditer(text):
            content = match.group().strip()
            start_offset = match.start()
            end_offset = match.end()
            line_number = text[:start_offset].count('\n') + 1
            
            # Parse key and value
            key_value = re.split(r'[:=]', content, 1)
            key = key_value[0].strip() if len(key_value) > 0 else ""
            value = key_value[1].strip() if len(key_value) > 1 else ""
            
            fragment = Fragment(
                type=FragmentType.KEY_VALUE,
                content=content,
                start_offset=start_offset,
                end_offset=end_offset,
                line_number=line_number,
                confidence=0.8,
                metadata={"key": key, "value": value}
            )
            fragments.append(fragment)
        
        logger.info(f"Extracted {len(fragments)} key-value pairs")
        return fragments
    
    @staticmethod
    def extract_text_blocks(text: str) -> List[Fragment]:
        """Extract text blocks (paragraphs)"""
        fragments = []
        
        # Split by double newlines to get paragraphs
        paragraphs = text.split('\n\n')
        current_offset = 0
        line_number = 1
        
        for para in paragraphs:
            if para.strip():
                start_offset = current_offset
                end_offset = start_offset + len(para)
                
                fragment = Fragment(
                    type=FragmentType.TEXT_BLOCK,
                    content=para,
                    start_offset=start_offset,
                    end_offset=end_offset,
                    line_number=line_number,
                    confidence=0.95,
                    metadata={"word_count": len(para.split())}
                )
                fragments.append(fragment)
                
                line_number += para.count('\n') + 2
            
            current_offset += len(para) + 2
        
        logger.info(f"Extracted {len(fragments)} text blocks")
        return fragments
    
    @staticmethod
    def extract_all_fragments(text: str) -> Dict[FragmentType, List[Fragment]]:
        """Extract all fragment types from text"""
        all_fragments = {
            FragmentType.JSON: FragmentExtractor.extract_json_fragments(text),
            FragmentType.HTML_TABLE: FragmentExtractor.extract_html_tables(text),
            FragmentType.CSV: FragmentExtractor.extract_csv_fragments(text),
            FragmentType.KEY_VALUE: FragmentExtractor.extract_kv_pairs(text),
            FragmentType.TEXT_BLOCK: FragmentExtractor.extract_text_blocks(text),
        }
        return all_fragments


class ExtractionMetrics:
    """Calculate precision, recall, and quality metrics"""
    
    @staticmethod
    def calculate_metrics(
        extracted_fragments: Dict[FragmentType, List[Fragment]],
        ground_truth: Optional[Dict[str, int]] = None
    ) -> Dict[str, Any]:
        """
        Calculate extraction metrics
        
        Args:
            extracted_fragments: Extracted fragments by type
            ground_truth: Expected fragment counts (optional)
            
        Returns:
            Metrics dictionary
        """
        metrics = {
            "total_fragments": sum(len(f) for f in extracted_fragments.values()),
            "by_type": {},
            "precision": 0.0,
            "recall": 0.0,
            "f1_score": 0.0,
            "average_confidence": 0.0,
        }
        
        # Metrics by type
        all_confidence_scores = []
        for ftype, fragments in extracted_fragments.items():
            count = len(fragments)
            avg_confidence = (
                sum(f.confidence for f in fragments) / count
                if count > 0
                else 0.0
            )
            
            metrics["by_type"][ftype.value] = {
                "count": count,
                "average_confidence": round(avg_confidence, 3),
            }
            
            all_confidence_scores.extend([f.confidence for f in fragments])
        
        # Average confidence across all fragments
        if all_confidence_scores:
            metrics["average_confidence"] = round(
                sum(all_confidence_scores) / len(all_confidence_scores),
                3
            )
        
        # Calculate precision/recall if ground truth provided
        if ground_truth:
            total_expected = sum(ground_truth.values())
            total_extracted = metrics["total_fragments"]
            
            if total_expected > 0:
                metrics["recall"] = round(total_extracted / total_expected, 3)
            
            if total_extracted > 0:
                metrics["precision"] = round(
                    min(total_extracted, total_expected) / total_extracted,
                    3
                )
            
            # F1 score
            if metrics["precision"] + metrics["recall"] > 0:
                metrics["f1_score"] = round(
                    2 * (metrics["precision"] * metrics["recall"]) /
                    (metrics["precision"] + metrics["recall"]),
                    3
                )
        
        logger.info(f"Extraction metrics: {metrics}")
        return metrics


class Phase1Parser:
    """Phase 1 - Complete parsing pipeline"""
    
    @staticmethod
    def parse_document(
        text: str,
        source_id: str,
        filename: str,
        mime_type: str,
        apply_ocr: bool = False
    ) -> Dict[str, Any]:
        """
        Parse document and extract fragments
        
        Args:
            text: Document text content
            source_id: Source identifier
            filename: Original filename
            mime_type: MIME type
            apply_ocr: Whether to apply OCR (for PDFs)
            
        Returns:
            Parsing result with fragments and metrics
        """
        
        # Extract fragments
        fragments_by_type = FragmentExtractor.extract_all_fragments(text)
        if mime_type == 'application/json':
            # A complete JSON document may be an array or deeply nested object.
            json.loads(text)
            fragments_by_type[FragmentType.JSON] = [Fragment(
                FragmentType.JSON, text, 0, len(text), 1, 1.0, {}
            )]
        
        # Calculate metrics
        metrics = ExtractionMetrics.calculate_metrics(fragments_by_type)
        
        # Flatten fragments for response
        all_fragments = []
        for ftype, fragments in fragments_by_type.items():
            all_fragments.extend([f.to_dict() for f in fragments])
        
        # Parsed summary
        parsed_summary = {
            "json_fragments": len(fragments_by_type[FragmentType.JSON]),
            "html_tables": len(fragments_by_type[FragmentType.HTML_TABLE]),
            "csv_fragments": len(fragments_by_type[FragmentType.CSV]),
            "kv_pairs": len(fragments_by_type[FragmentType.KEY_VALUE]),
            "text_blocks": len(fragments_by_type[FragmentType.TEXT_BLOCK]),
            "ocr_used": apply_ocr,
            "ocr_quality": 0.0 if apply_ocr else None,
        }
        
        return {
            "source_id": source_id,
            "filename": filename,
            "mime_type": mime_type,
            "parsed_summary": parsed_summary,
            "fragments": all_fragments,
            "metrics": metrics,
            "total_fragments_extracted": len(all_fragments),
        }


class TestDataGenerator:
    """Generate test data for Tier A/B/C testing"""
    
    @staticmethod
    def generate_tier_a() -> Dict[str, Any]:
        """Tier A: Simple structured data"""
        return {
            "name": "tier_a_simple",
            "description": "Simple structured data with basic fragments",
            "content": """
{
  "name": "John Doe",
  "email": "john@example.com"
}

Name: John Doe
Email: john@example.com
Age: 30

This is a text block with some content.

<table>
  <tr><th>Column 1</th><th>Column 2</th></tr>
  <tr><td>Value 1</td><td>Value 2</td></tr>
</table>

id,name,value
1,item1,100
2,item2,200
""",
            "ground_truth": {
                "json_fragments": 1,
                "html_tables": 1,
                "csv_fragments": 1,
                "kv_pairs": 2,
                "text_blocks": 2,
            }
        }
    
    @staticmethod
    def generate_tier_b() -> Dict[str, Any]:
        """Tier B: Mixed structured and unstructured"""
        return {
            "name": "tier_b_mixed",
            "description": "Mixed structured and unstructured data",
            "content": """
{
  "users": [
    {"id": 1, "name": "Alice"},
    {"id": 2, "name": "Bob"}
  ]
}

User Profile:
ID: U123
Name: Alice Smith
Status: Active

Long text block describing the user's information and background.
This contains multiple sentences and paragraphs with various details.

<table>
  <tr><th>ID</th><th>Name</th><th>Role</th></tr>
  <tr><td>1</td><td>Alice</td><td>Admin</td></tr>
  <tr><td>2</td><td>Bob</td><td>User</td></tr>
  <tr><td>3</td><td>Charlie</td><td>Viewer</td></tr>
</table>

product_id,product_name,price
P001,Widget A,29.99
P002,Widget B,39.99
P003,Widget C,49.99
""",
            "ground_truth": {
                "json_fragments": 1,
                "html_tables": 1,
                "csv_fragments": 1,
                "kv_pairs": 3,
                "text_blocks": 2,
            }
        }
    
    @staticmethod
    def generate_tier_c() -> Dict[str, Any]:
        """Tier C: Complex mixed formats"""
        return {
            "name": "tier_c_complex",
            "description": "Complex data with multiple nested structures",
            "content": """
{
  "report": {
    "date": "2025-11-16",
    "data": [1, 2, 3]
  }
}

Configuration:
Host: localhost
Port: 8501
Debug: true

Complex multi-paragraph text block explaining the system architecture
and various design decisions. This includes information about scalability,
performance considerations, and future enhancements.

<table>
  <tr><th>Metric</th><th>Value</th><th>Unit</th></tr>
  <tr><td>CPU Usage</td><td>45</td><td>%</td></tr>
  <tr><td>Memory</td><td>2048</td><td>MB</td></tr>
  <tr><td>Disk</td><td>500</td><td>GB</td></tr>
</table>

metric,timestamp,value
cpu_usage,2025-11-16T10:00:00,45.2
memory_usage,2025-11-16T10:00:00,2048
disk_usage,2025-11-16T10:00:00,500

Additional notes and metadata.
More detailed information about the report.
""",
            "ground_truth": {
                "json_fragments": 1,
                "html_tables": 1,
                "csv_fragments": 1,
                "kv_pairs": 3,
                "text_blocks": 3,
            }
        }
    
    @staticmethod
    def get_all_test_data() -> Dict[str, Dict]:
        """Get all test tiers"""
        return {
            "tier_a": TestDataGenerator.generate_tier_a(),
            "tier_b": TestDataGenerator.generate_tier_b(),
            "tier_c": TestDataGenerator.generate_tier_c(),
        }
