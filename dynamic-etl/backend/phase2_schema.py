"""
Phase 2 - Schema Extraction & Validation
Canonical schema representation with database compatibility verification
"""

import json
import re
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, asdict, field
from enum import Enum
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class SQLType(str, Enum):
    """SQL data types"""
    VARCHAR = "VARCHAR"
    TEXT = "TEXT"
    INTEGER = "INTEGER"
    BIGINT = "BIGINT"
    DECIMAL = "DECIMAL"
    FLOAT = "FLOAT"
    BOOLEAN = "BOOLEAN"
    DATE = "DATE"
    TIMESTAMP = "TIMESTAMP"
    JSON = "JSON"
    UUID = "UUID"


class NoSQLType(str, Enum):
    """NoSQL data types"""
    STRING = "string"
    NUMBER = "number"
    BOOLEAN = "boolean"
    DATE = "date"
    OBJECT = "object"
    ARRAY = "array"
    BINARY = "binary"


class DatabaseProvider(str, Enum):
    """Supported database providers"""
    POSTGRESQL = "postgresql"
    MYSQL = "mysql"
    MONGODB = "mongodb"
    DYNAMODB = "dynamodb"
    SNOWFLAKE = "snowflake"
    BIGQUERY = "bigquery"


@dataclass
class FieldMapping:
    """Mapping of a field to different database types"""
    name: str
    sql_type: SQLType
    nosql_type: NoSQLType
    sql_constraint: Optional[str] = None
    nosql_format: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "sql_type": self.sql_type.value,
            "nosql_type": self.nosql_type.value,
            "sql_constraint": self.sql_constraint,
            "nosql_format": self.nosql_format,
        }


@dataclass
class SourceOffset:
    """Track where a field was detected in the source document"""
    fragment_type: str
    start_offset: int
    end_offset: int
    line_number: int
    confidence: float


@dataclass
class SchemaField:
    """Represents a single field in the schema"""
    name: str
    path: str
    type: str
    nullable: bool
    example_value: Any
    confidence: float
    source_offsets: List[SourceOffset]
    suggested_index: bool
    detected_format: Optional[str] = None
    sample_values: List[Any] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "path": self.path,
            "type": self.type,
            "nullable": self.nullable,
            "example_value": self.example_value,
            "confidence": self.confidence,
            "source_offsets": [
                {
                    "fragment_type": offset.fragment_type,
                    "start_offset": offset.start_offset,
                    "end_offset": offset.end_offset,
                    "line_number": offset.line_number,
                    "confidence": offset.confidence,
                }
                for offset in self.source_offsets
            ],
            "suggested_index": self.suggested_index,
            "detected_format": self.detected_format,
            "sample_values": self.sample_values[:5],  # Limit to 5 samples
        }


@dataclass
class PrimaryKeyCandidate:
    """Candidate for primary key with scoring"""
    field_name: str
    score: float
    reasons: List[str]
    uniqueness_confidence: float
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "field_name": self.field_name,
            "score": self.score,
            "reasons": self.reasons,
            "uniqueness_confidence": self.uniqueness_confidence,
        }


@dataclass
class CanonicalSchema:
    """Canonical schema representation"""
    schema_id: str
    generated_at: str
    source_file: str
    mime_type: str
    total_fields: int
    fields: List[SchemaField]
    primary_key_candidates: List[PrimaryKeyCandidate]
    compatible_dbs: List[DatabaseProvider]
    migration_notes: Dict[str, str]
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_id": self.schema_id,
            "generated_at": self.generated_at,
            "source_file": self.source_file,
            "mime_type": self.mime_type,
            "total_fields": self.total_fields,
            "fields": [f.to_dict() for f in self.fields],
            "primary_key_candidates": [pk.to_dict() for pk in self.primary_key_candidates],
            "compatible_dbs": [db.value for db in self.compatible_dbs],
            "migration_notes": self.migration_notes,
            "created_at": self.created_at,
        }


    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'CanonicalSchema':
        """Restore a stored schema including nested dataclasses and provider enums."""
        return cls(**{
            **data,
            'fields': [SchemaField(**{
                **f, 'source_offsets': [SourceOffset(**offset) for offset in f['source_offsets']]
            }) for f in data['fields']],
            'primary_key_candidates': [PrimaryKeyCandidate(**pk) for pk in data['primary_key_candidates']],
            'compatible_dbs': [DatabaseProvider(db) for db in data['compatible_dbs']],
        })


class TypeDetector:
    """Detect and map data types from sample values"""
    
    # Patterns for type detection
    EMAIL_PATTERN = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')
    UUID_PATTERN = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', re.IGNORECASE)
    ISO_DATE_PATTERN = re.compile(r'^\d{4}-\d{2}-\d{2}$')
    ISO_DATETIME_PATTERN = re.compile(r'^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}')
    URL_PATTERN = re.compile(r'^https?://[^\s]+$')
    
    @staticmethod
    def detect_type(value: Any) -> Tuple[str, Optional[str], float]:
        """
        Detect type of value and return (base_type, format, confidence)
        """
        if value is None:
            return "null", None, 1.0
        
        if isinstance(value, bool):
            return "boolean", None, 1.0
        
        if isinstance(value, int):
            return "integer", None, 1.0
        
        if isinstance(value, float):
            return "decimal", None, 1.0
        
        if isinstance(value, dict):
            return "object", None, 1.0
        
        if isinstance(value, list):
            return "array", None, 1.0
        
        if isinstance(value, str):
            value_lower = value.lower().strip()
            
            # Check for boolean strings
            if value_lower in ('true', 'false', 'yes', 'no', 'on', 'off'):
                return "boolean", None, 0.9
            
            # Check for numeric strings
            try:
                int(value)
                return "integer", None, 0.85
            except ValueError:
                pass
            
            try:
                float(value)
                return "decimal", None, 0.85
            except ValueError:
                pass
            
            # Check for UUID
            if TypeDetector.UUID_PATTERN.match(value):
                return "uuid", None, 0.95
            
            # Check for email
            if TypeDetector.EMAIL_PATTERN.match(value):
                return "email", None, 0.95
            
            # Check for URL
            if TypeDetector.URL_PATTERN.match(value):
                return "url", "uri", 0.95
            
            # Check for ISO datetime
            if TypeDetector.ISO_DATETIME_PATTERN.match(value):
                return "datetime", "iso8601", 0.95
            
            # Check for ISO date
            if TypeDetector.ISO_DATE_PATTERN.match(value):
                return "date", "iso8601", 0.95
            
            # Default to text
            return "text", None, 0.8
        
        return "unknown", None, 0.5
    
    @staticmethod
    def map_to_sql(base_type: str, format_hint: Optional[str] = None) -> SQLType:
        """Map detected type to SQL type"""
        type_map = {
            "null": SQLType.TEXT,
            "boolean": SQLType.BOOLEAN,
            "integer": SQLType.BIGINT,
            "decimal": SQLType.DECIMAL,
            "object": SQLType.JSON,
            "array": SQLType.JSON,
            "uuid": SQLType.UUID,
            "email": SQLType.VARCHAR,
            "url": SQLType.TEXT,
            "date": SQLType.DATE,
            "datetime": SQLType.TIMESTAMP,
            "text": SQLType.TEXT,
            "unknown": SQLType.TEXT,
        }
        return type_map.get(base_type, SQLType.TEXT)
    
    @staticmethod
    def map_to_nosql(base_type: str, format_hint: Optional[str] = None) -> Tuple[NoSQLType, Optional[str]]:
        """Map detected type to NoSQL type with format"""
        type_map = {
            "null": (NoSQLType.STRING, None),
            "boolean": (NoSQLType.BOOLEAN, None),
            "integer": (NoSQLType.NUMBER, None),
            "decimal": (NoSQLType.NUMBER, None),
            "object": (NoSQLType.OBJECT, None),
            "array": (NoSQLType.ARRAY, None),
            "uuid": (NoSQLType.STRING, "uuid"),
            "email": (NoSQLType.STRING, "email"),
            "url": (NoSQLType.STRING, "uri"),
            "date": (NoSQLType.DATE, "iso8601"),
            "datetime": (NoSQLType.DATE, "iso8601"),
            "text": (NoSQLType.STRING, None),
            "unknown": (NoSQLType.STRING, None),
        }
        return type_map.get(base_type, (NoSQLType.STRING, None))


class SchemaExtractor:
    """Extract canonical schema from parsed documents"""
    
    @staticmethod
    def extract_schema(
        source_id: str,
        schema_id: str,
        filename: str,
        mime_type: str,
        fragments: List[Dict[str, Any]]
    ) -> CanonicalSchema:
        """
        Extract canonical schema from fragments
        
        Args:
            source_id: Source identifier
            schema_id: Schema identifier
            filename: Source filename
            mime_type: Source MIME type
            fragments: List of extracted fragments with metadata
            
        Returns:
            CanonicalSchema with all metadata
        """
        
        fields = {}
        
        # Process fragments to extract fields
        for fragment in fragments:
            fragment_type = fragment.get('type', 'unknown')
            content = fragment.get('content', '')
            start_offset = fragment.get('start_offset', 0)
            end_offset = fragment.get('end_offset', 0)
            line_number = fragment.get('line_number', 0)
            confidence = fragment.get('confidence', 0.0)
            
            # Extract field information based on fragment type
            extracted_fields = SchemaExtractor._extract_fields_from_fragment(
                fragment_type, content
            )
            
            # Merge fields
            for field_info in extracted_fields:
                field_name = field_info['name']
                
                if field_name not in fields:
                    fields[field_name] = {
                        'name': field_name,
                        'path': field_info.get('path', f"$.{field_name}"),
                        'type': field_info.get('type', 'text'),
                        'nullable': True,
                        'values': [],
                        'source_offsets': [],
                        'confidences': [],
                    }
                
                # Add value
                if 'value' in field_info:
                    fields[field_name]['values'].append(field_info['value'])
                
                # Add source offset
                offset = SourceOffset(
                    fragment_type=fragment_type,
                    start_offset=start_offset,
                    end_offset=end_offset,
                    line_number=line_number,
                    confidence=confidence
                )
                fields[field_name]['source_offsets'].append(offset)
                fields[field_name]['confidences'].append(confidence)
        
        # Convert to SchemaField objects
        schema_fields = []
        for field_name, field_data in fields.items():
            values = field_data['values']
            
            # Determine type
            if values:
                base_type, format_hint, type_confidence = TypeDetector.detect_type(values[0])
            else:
                base_type, format_hint, type_confidence = "text", None, 0.5
            
            # Determine if indexable
            suggested_index = (
                base_type in ('uuid', 'email', 'integer', 'date', 'datetime') or
                'id' in field_name.lower() or
                'key' in field_name.lower()
            )
            
            # Calculate average confidence
            avg_confidence = (
                sum(field_data['confidences']) / len(field_data['confidences'])
                if field_data['confidences']
                else 0.5
            )
            
            schema_field = SchemaField(
                name=field_name,
                path=field_data['path'],
                type=base_type,
                nullable=True,
                example_value=values[0] if values else None,
                confidence=min(avg_confidence, type_confidence),
                source_offsets=field_data['source_offsets'],
                suggested_index=suggested_index,
                detected_format=format_hint,
                sample_values=values[:5],
            )
            schema_fields.append(schema_field)
        
        # Find primary key candidates
        pk_candidates = SchemaExtractor._find_primary_key_candidates(schema_fields)
        
        # Determine compatible databases
        compatible_dbs = SchemaExtractor._determine_compatible_dbs(schema_fields)
        
        # Generate migration notes
        migration_notes = SchemaExtractor._generate_migration_notes(schema_fields, compatible_dbs)
        
        canonical_schema = CanonicalSchema(
            schema_id=schema_id,
            generated_at=datetime.utcnow().isoformat(),
            source_file=filename,
            mime_type=mime_type,
            total_fields=len(schema_fields),
            fields=schema_fields,
            primary_key_candidates=pk_candidates,
            compatible_dbs=compatible_dbs,
            migration_notes=migration_notes,
        )
        
        logger.info(f"Extracted schema with {len(schema_fields)} fields")
        return canonical_schema
    
    @staticmethod
    def _extract_fields_from_fragment(fragment_type: str, content: str) -> List[Dict[str, Any]]:
        """Extract fields from a fragment based on its type"""
        fields = []
        
        if fragment_type == 'json_fragment':
            try:
                data = json.loads(content)
                fields = SchemaExtractor._extract_from_json(data)
            except json.JSONDecodeError:
                pass
        
        elif fragment_type == 'csv_fragment':
            fields = SchemaExtractor._extract_from_csv(content)
        
        elif fragment_type == 'key_value_pair':
            fields = SchemaExtractor._extract_from_kv(content)
        
        elif fragment_type == 'html_table':
            fields = SchemaExtractor._extract_from_html_table(content)
        
        elif fragment_type == 'text_block':
            fields = SchemaExtractor._extract_from_text(content)
        
        return fields
    
    @staticmethod
    def _extract_from_json(data: Any, prefix: str = "") -> List[Dict[str, Any]]:
        """Extract fields from JSON object"""
        fields = []
        
        if isinstance(data, dict):
            for key, value in data.items():
                field_path = f"{prefix}.{key}" if prefix else key
                
                if isinstance(value, (dict, list)):
                    fields.extend(SchemaExtractor._extract_from_json(value, field_path))
                else:
                    fields.append({
                        'name': key,
                        'path': f"$.{field_path}",
                        'value': value,
                        'type': type(value).__name__,
                    })
        elif isinstance(data, list) and len(data) > 0:
            fields.extend(SchemaExtractor._extract_from_json(data[0], prefix))
        
        return fields
    
    @staticmethod
    def _extract_from_csv(content: str) -> List[Dict[str, Any]]:
        """Extract fields from CSV content"""
        lines = content.strip().split('\n')
        if len(lines) < 1:
            return []
        
        headers = [h.strip() for h in lines[0].split(',')]
        fields = []
        
        for header in headers:
            fields.append({
                'name': header,
                'path': f"$.{header}",
                'type': 'text',
            })
        
        # Extract sample values from first data row
        if len(lines) > 1:
            values = [v.strip() for v in lines[1].split(',')]
            for i, header in enumerate(headers):
                if i < len(values):
                    fields[i]['value'] = values[i]
        
        return fields
    
    @staticmethod
    def _extract_from_kv(content: str) -> List[Dict[str, Any]]:
        """Extract field from key-value pair"""
        parts = re.split(r'[:=]', content, 1)
        if len(parts) == 2:
            key = parts[0].strip()
            value = parts[1].strip()
            return [{
                'name': key,
                'path': f"$.{key}",
                'value': value,
                'type': 'text',
            }]
        return []
    
    @staticmethod
    def _extract_from_html_table(content: str) -> List[Dict[str, Any]]:
        """Extract fields from HTML table"""
        fields = []
        
        # Extract headers
        headers = re.findall(r'<th[^>]*>([^<]+)</th>', content, re.IGNORECASE)
        
        for header in headers:
            header_clean = header.strip()
            fields.append({
                'name': header_clean,
                'path': f"$.{header_clean}",
                'type': 'text',
            })
        
        return fields
    
    @staticmethod
    def _extract_from_text(content: str) -> List[Dict[str, Any]]:
        """Extract fields from text block"""
        # Very basic: treat entire block as single field
        return [{
            'name': 'content',
            'path': '$.content',
            'value': content,
            'type': 'text',
        }]
    
    @staticmethod
    def _find_primary_key_candidates(fields: List[SchemaField]) -> List[PrimaryKeyCandidate]:
        """Identify primary key candidates"""
        candidates = []
        
        for field in fields:
            score = 0.0
            reasons = []
            
            # ID-like names
            if 'id' in field.name.lower():
                score += 0.4
                reasons.append("Field name contains 'id'")
            
            # UUID type
            if field.type == 'uuid':
                score += 0.5
                reasons.append("UUID type detected")
            
            # Uniqueness from high confidence
            if field.confidence > 0.9:
                score += 0.2
                reasons.append("High extraction confidence")
            
            # Suggested index
            if field.suggested_index:
                score += 0.1
                reasons.append("Suggested as index candidate")
            
            if score > 0.3:
                candidates.append(PrimaryKeyCandidate(
                    field_name=field.name,
                    score=min(score, 1.0),
                    reasons=reasons,
                    uniqueness_confidence=min(score * 0.8, 0.95),
                ))
        
        # Sort by score
        candidates.sort(key=lambda c: c.score, reverse=True)
        return candidates[:3]  # Top 3
    
    @staticmethod
    def _determine_compatible_dbs(fields: List[SchemaField]) -> List[DatabaseProvider]:
        """Determine which databases are compatible - PostgreSQL for SQL, MongoDB for NoSQL"""
        # Only support PostgreSQL (SQL) and MongoDB (NoSQL)
        compatible = [
            DatabaseProvider.POSTGRESQL,
            DatabaseProvider.MONGODB,
        ]
        
        return compatible
    
    @staticmethod
    def _generate_migration_notes(
        fields: List[SchemaField],
        compatible_dbs: List[DatabaseProvider]
    ) -> Dict[str, str]:
        """Generate migration notes for each database"""
        notes = {}
        
        for db in compatible_dbs:
            db_notes = []
            
            if db in (DatabaseProvider.POSTGRESQL, DatabaseProvider.MYSQL):
                # SQL notes
                date_fields = [f.name for f in fields if f.type in ('date', 'datetime')]
                if date_fields:
                    db_notes.append(f"Date fields ({', '.join(date_fields)}) use ISO8601 format")
                
                json_fields = [f.name for f in fields if f.type in ('object', 'array')]
                if json_fields:
                    db_notes.append(f"Complex fields ({', '.join(json_fields)}) stored as JSON")
                
                indexed_fields = [f.name for f in fields if f.suggested_index]
                if indexed_fields:
                    db_notes.append(f"Suggested indexes: {', '.join(indexed_fields)}")
            
            elif db in (DatabaseProvider.MONGODB, DatabaseProvider.DYNAMODB):
                # NoSQL notes
                db_notes.append("Store date fields as ISO8601 strings or numeric timestamps")
                
                nullable_fields = [f.name for f in fields if f.nullable]
                if nullable_fields:
                    db_notes.append(f"Nullable fields ({len(nullable_fields)}) can be omitted")
            
            notes[db.value] = "; ".join(db_notes) if db_notes else "Compatible with standard schema"
        
        return notes


class SchemaValidator:
    """Validate schema representation and database compatibility"""
    
    @staticmethod
    def generate_sql_ddl(schema: CanonicalSchema, db_type: DatabaseProvider) -> str:
        """Generate SQL DDL for schema"""
        
        if db_type == DatabaseProvider.POSTGRESQL:
            return SchemaValidator._generate_postgresql_ddl(schema)
        elif db_type == DatabaseProvider.MYSQL:
            return SchemaValidator._generate_mysql_ddl(schema)
        elif db_type == DatabaseProvider.SNOWFLAKE:
            return SchemaValidator._generate_snowflake_ddl(schema)
        else:
            return ""
    
    @staticmethod
    def _generate_postgresql_ddl(schema: CanonicalSchema) -> str:
        """Generate PostgreSQL DDL"""
        lines = [f"CREATE TABLE {schema.schema_id} ("]
        
        for field in schema.fields:
            sql_type = TypeDetector.map_to_sql(field.type)
            nullable = "NULL" if field.nullable else "NOT NULL"
            
            if field.suggested_index:
                line = f"  {field.name} {sql_type.value} {nullable},"
            else:
                line = f"  {field.name} {sql_type.value} {nullable},"
            
            lines.append(line)
        
        # Add primary key if candidates exist
        if schema.primary_key_candidates:
            pk_field = schema.primary_key_candidates[0].field_name
            lines.append(f"  PRIMARY KEY ({pk_field})")
        
        lines[-1] = lines[-1].rstrip(',')  # Remove last comma
        lines.append(");")
        
        # Add indexes
        for field in schema.fields:
            if field.suggested_index:
                lines.append(f"CREATE INDEX idx_{field.name} ON {schema.schema_id} ({field.name});")
        
        return "\n".join(lines)
    
    @staticmethod
    def _generate_mysql_ddl(schema: CanonicalSchema) -> str:
        """Generate MySQL DDL"""
        lines = [f"CREATE TABLE {schema.schema_id} ("]
        
        for field in schema.fields:
            sql_type = TypeDetector.map_to_sql(field.type)
            nullable = "NULL" if field.nullable else "NOT NULL"
            line = f"  {field.name} {sql_type.value} {nullable},"
            lines.append(line)
        
        if schema.primary_key_candidates:
            pk_field = schema.primary_key_candidates[0].field_name
            lines.append(f"  PRIMARY KEY ({pk_field})")
        
        lines[-1] = lines[-1].rstrip(',')
        lines.append(");")
        
        for field in schema.fields:
            if field.suggested_index:
                lines.append(f"CREATE INDEX idx_{field.name} ON {schema.schema_id} ({field.name});")
        
        return "\n".join(lines)
    
    @staticmethod
    def _generate_snowflake_ddl(schema: CanonicalSchema) -> str:
        """Generate Snowflake DDL"""
        lines = [f"CREATE TABLE {schema.schema_id} ("]
        
        for field in schema.fields:
            sql_type = TypeDetector.map_to_sql(field.type)
            nullable = "NULL" if field.nullable else "NOT NULL"
            line = f"  {field.name} {sql_type.value} {nullable},"
            lines.append(line)
        
        lines[-1] = lines[-1].rstrip(',')
        lines.append(");")
        
        return "\n".join(lines)
    
    @staticmethod
    def generate_mongodb_schema(schema: CanonicalSchema) -> Dict[str, Any]:
        """Generate MongoDB collection schema"""
        properties = {}
        required = []
        
        for field in schema.fields:
            nosql_type, format_hint = TypeDetector.map_to_nosql(field.type, field.detected_format)
            
            field_schema = {
                "type": nosql_type.value,
                "description": f"Field extracted with {field.confidence:.0%} confidence",
            }
            
            if format_hint:
                field_schema["format"] = format_hint
            
            if field.example_value is not None:
                field_schema["example"] = str(field.example_value)
            
            properties[field.name] = field_schema
            
            if not field.nullable:
                required.append(field.name)
        
        return {
            "bsonType": "object",
            "title": schema.schema_id,
            "description": f"Schema from {schema.source_file}",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        }
    
    @staticmethod
    def validate_schema_representation(schema: CanonicalSchema) -> Dict[str, Any]:
        """Validate schema is in canonical form"""
        validation_results = {
            "valid": True,
            "checks": [],
            "warnings": [],
            "errors": [],
        }
        
        # Check required fields
        required_attrs = ['schema_id', 'generated_at', 'fields', 'primary_key_candidates', 'compatible_dbs']
        for attr in required_attrs:
            if hasattr(schema, attr):
                validation_results["checks"].append(f"✓ {attr} present")
            else:
                validation_results["errors"].append(f"Missing required attribute: {attr}")
                validation_results["valid"] = False
        
        # Check field schema
        for field in schema.fields:
            required_field_attrs = ['name', 'path', 'type', 'nullable', 'confidence', 'source_offsets']
            for attr in required_field_attrs:
                if not hasattr(field, attr):
                    validation_results["warnings"].append(f"Field {field.name} missing {attr}")
        
        # Check type mapping
        for field in schema.fields:
            sql_type = TypeDetector.map_to_sql(field.type)
            nosql_type, _ = TypeDetector.map_to_nosql(field.type, field.detected_format)
            
            if not sql_type or not nosql_type:
                validation_results["errors"].append(f"Invalid type mapping for field {field.name}")
                validation_results["valid"] = False
        
        # Check database compatibility
        if not schema.compatible_dbs:
            validation_results["warnings"].append("No compatible databases specified")
        
        # Check migration notes
        for db in schema.compatible_dbs:
            if db.value not in schema.migration_notes:
                validation_results["warnings"].append(f"Missing migration notes for {db.value}")
        
        return validation_results
