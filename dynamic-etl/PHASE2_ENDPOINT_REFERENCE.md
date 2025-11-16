# Phase 2 - GET /schema Endpoint Reference

## Endpoint Specification

### GET /schema?source_id=

**Description:** Retrieve canonical schema metadata for a given data source

**Parameters:**
- `source_id` (string, required): Unique source identifier

**Response:** 200 OK with CanonicalSchema object

```json
{
  "schema_id": "schema_<random>",
  "generated_at": "2025-11-16T10:30:00.000000",
  "source_file": "uploaded_filename.ext",
  "mime_type": "application/json|text/plain|application/pdf|etc",
  "total_fields": <number>,
  "fields": [
    {
      "name": "<field_name>",
      "path": "$.<field_path>",
      "type": "<base_type>",
      "nullable": <boolean>,
      "example_value": <any>,
      "confidence": <0.0-1.0>,
      "detected_format": "<format_hint|null>",
      "suggested_index": <boolean>,
      "sample_values": [<value1>, <value2>, ...]
    }
  ],
  "primary_key_candidates": [
    {
      "field_name": "<field_name>",
      "score": <0.0-1.0>,
      "reasons": ["reason1", "reason2"],
      "uniqueness_confidence": <0.0-1.0>
    }
  ],
  "compatible_dbs": ["postgresql", "mongodb", ...],
  "migration_notes": {
    "<db_provider>": "Migration guidance text"
  },
  "created_at": "2025-11-16T10:30:00.000000"
}
```

## Type Mappings

### Base Types Detected
- `boolean` - True/False values
- `integer` - Whole numbers
- `decimal` - Floating point numbers
- `uuid` - UUID format (format: uuid)
- `email` - Email addresses (format: email)
- `url` - URLs (format: uri)
- `date` - Date-only (format: iso8601)
- `datetime` - Date and time (format: iso8601)
- `text` - Text content
- `object` - Complex objects
- `array` - Collections

### SQL Type Mapping

| Base Type | PostgreSQL | MySQL | Snowflake |
|-----------|-----------|-------|-----------|
| boolean | BOOLEAN | BOOLEAN | BOOLEAN |
| integer | BIGINT | BIGINT | NUMBER |
| decimal | DECIMAL | DECIMAL | DECIMAL |
| uuid | UUID | VARCHAR(36) | VARCHAR |
| email | VARCHAR | VARCHAR | VARCHAR |
| url | TEXT | TEXT | TEXT |
| date | DATE | DATE | DATE |
| datetime | TIMESTAMP | TIMESTAMP | TIMESTAMP_NTZ |
| text | TEXT | TEXT | TEXT |
| object | JSON | JSON | OBJECT |
| array | JSON | JSON | ARRAY |

### NoSQL Type Mapping

| Base Type | MongoDB | DynamoDB | Format |
|-----------|---------|----------|--------|
| boolean | boolean | BOOL | - |
| integer | number | N | - |
| decimal | number | N | - |
| uuid | string | S | uuid |
| email | string | S | email |
| url | string | S | uri |
| date | date | S | iso8601 |
| datetime | date | S | iso8601 |
| text | string | S | - |
| object | object | M | - |
| array | array | L | - |

## Field Schema

### Field Object Structure

```typescript
interface SchemaField {
  name: string;                    // Field identifier
  path: string;                    // JSONPath expression
  type: string;                    // Base data type
  nullable: boolean;               // Can be NULL/None
  example_value: any;              // Sample value from data
  confidence: number;              // 0.0-1.0 extraction confidence
  detected_format: string | null;  // Format hint (iso8601, uuid, email, uri)
  suggested_index: boolean;        // Index recommendation
  sample_values: any[];            // Up to 5 example values
  source_offsets: SourceOffset[]; // Fragment locations
}

interface SourceOffset {
  fragment_type: string;           // Fragment type (json, csv, etc)
  start_offset: number;            // Character offset in source
  end_offset: number;              // End offset
  line_number: number;             // Line number in source
  confidence: number;              // Detection confidence
}
```

## Primary Key Candidates

### Candidate Scoring

Score factors (cumulative):
- ID-like names (`id`, `pk_*`, `_id`): +0.4
- UUID type: +0.5
- High extraction confidence (>0.9): +0.2
- Suggested index: +0.1

**Top 3 candidates returned**, sorted by score descending.

### Example

```json
{
  "primary_key_candidates": [
    {
      "field_name": "user_id",
      "score": 0.95,
      "reasons": [
        "Field name contains 'id'",
        "UUID type detected",
        "High extraction confidence"
      ],
      "uniqueness_confidence": 0.95
    },
    {
      "field_name": "email",
      "score": 0.65,
      "reasons": [
        "High extraction confidence",
        "Email format detected"
      ],
      "uniqueness_confidence": 0.65
    }
  ]
}
```

## Compatible Databases

### Automatic Selection Rules

**Always Compatible:**
- PostgreSQL (full SQL support)
- MongoDB (schema flexibility)

**Conditionally Compatible:**
- MySQL: Compatible if no JSON/object types detected
- DynamoDB: Compatible if <10 fields AND no complex types
- Snowflake: Compatible if <50 fields
- BigQuery: Compatible if <50 fields

### Database-Specific Notes

#### PostgreSQL
- Supports all types natively
- JSON columns for complex data
- UUID type recommended
- Indexes on ID fields
- Timezone-aware TIMESTAMP

#### MySQL
- Limited JSON support
- VARCHAR for UUIDs
- No UUID native type
- Index on ID and date fields
- UTC timestamps recommended

#### MongoDB
- Schema validation with JSON Schema
- All types stored as BSON
- Dates stored as ISO8601 strings or timestamps
- Flexible schema for nullable fields
- No explicit indexing in schema

#### DynamoDB
- Limited to <10 fields
- String and Number types only
- Dates as ISO8601 strings
- Simplified schema

#### Snowflake
- Supports complex types (OBJECT, ARRAY)
- Automatic schema detection
- Performance optimization recommended
- Column-store optimized

#### BigQuery
- Supports nested and repeated fields
- Automatic schema detection
- Cost optimization via partitioning
- High concurrency support

## Migration Notes

Example migration notes per database:

```json
{
  "migration_notes": {
    "postgresql": "Date fields (created_at, updated_at) use ISO8601 format; Complex fields (metadata, tags) stored as JSON; Suggested indexes: created_at, user_id",
    "mongodb": "Store date fields as ISO8601 strings or numeric timestamps; Nullable fields (metadata) can be omitted from documents; Use compound indexes for frequently queried field combinations",
    "mysql": "UUID fields stored as VARCHAR(36); Dates use TIMESTAMP with UTC timezone; Complex fields stored as JSON strings; Consider partitioning by created_at for large tables",
    "snowflake": "Automatic schema detection available; Dates stored as TIMESTAMP_NTZ (recommended) or DATE; JSON columns for complex objects; Enable query result caching for repeated queries"
  }
}
```

## Integration with Phases

### Phase Flow
1. **Phase 0** - Validates upload contract (MIME type, file size, signature)
2. **Phase 1** - Extracts fragments (JSON, CSV, tables, key-value pairs)
3. **Phase 2** - Generates canonical schema from fragments
   - Detects types from fragment content
   - Determines nullability from frequency
   - Identifies primary key candidates
   - Generates SQL/NoSQL schemas
   - Validates database compatibility

### Data Flow

```
Upload File
    ↓
[Phase 0] Validation
    ↓
[Phase 1] Fragment Extraction → Fragments with offsets & confidence
    ↓
[Phase 2] Schema Extraction → CanonicalSchema object
    ↓
GET /schema?source_id= → JSON response
    ↓
Database DDL generation (SQL/NoSQL)
```

## Example Usage in Streamlit

### Accessing Schema
```python
# After upload, canonical schema is stored
source_id = "sample"
schema = st.session_state.canonical_schemas[source_id]

# Convert to dictionary
schema_dict = schema.to_dict()

# Access components
print(schema_dict['schema_id'])
print(schema_dict['compatible_dbs'])
print(schema_dict['fields'])
```

### Generating DDL
```python
from phase2_schema import SchemaValidator, DatabaseProvider

# Generate PostgreSQL DDL
ddl = SchemaValidator.generate_sql_ddl(schema, DatabaseProvider.POSTGRESQL)
print(ddl)

# Generate MongoDB schema
mongo_schema = SchemaValidator.generate_mongodb_schema(schema)
print(json.dumps(mongo_schema, indent=2))
```

### Validating Schema
```python
from phase2_schema import SchemaValidator

validation = SchemaValidator.validate_schema_representation(schema)
print(f"Valid: {validation['valid']}")
print(f"Checks: {validation['checks']}")
print(f"Warnings: {validation['warnings']}")
print(f"Errors: {validation['errors']}")
```

## Error Handling

### Validation Errors

```json
{
  "valid": false,
  "checks": ["✓ schema_id present", "✓ generated_at present"],
  "warnings": [
    "No primary key candidates identified",
    "Field 'metadata' missing detected_format"
  ],
  "errors": [
    "Invalid type mapping for field 'custom_type'",
    "Missing migration notes for mongodb"
  ]
}
```

### Common Issues

1. **No fields extracted**
   - Upload file with structured data (JSON, CSV)
   - Ensure data matches expected patterns

2. **Type detection low confidence**
   - Provide more sample values
   - Use explicit type hints in data

3. **Database incompatibility**
   - Some DBs don't support complex types
   - Consider using JSON columns or denormalization

## Performance Characteristics

- Schema extraction: O(n) where n = number of fragments
- Type detection: O(m) where m = sample values per field
- DDL generation: O(f) where f = number of fields
- Typical time: <100ms for 50 fields

## Caching and State

- Schemas cached in session state: `st.session_state.canonical_schemas`
- Parse results cached: `st.session_state.parse_results`
- Multiple schemas per session supported
- Schemas persist during session lifetime

---

**Implementation Status:** Production Ready ✅
