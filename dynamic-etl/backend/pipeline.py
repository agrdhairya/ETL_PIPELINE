"""The upload pipeline, independent of Streamlit for testing."""
from datetime import datetime, timezone
from io import BytesIO
from uuid import uuid4

from phase0_validation import Phase0Validator
from phase1_parsing import Phase1Parser
from phase2_schema import SchemaExtractor


def prepare_upload(source_id, content, filename, mime_type):
    source_id = source_id.strip()
    if not filename or len(filename) > 200:
        raise ValueError("Filename must be 1-200 characters.")
    validation = Phase0Validator.validate_upload_contract(
        source_id, filename, content, mime_type
    )
    if not validation["contract_met"]:
        raise ValueError("; ".join(validation["errors"]))

    if mime_type == "application/pdf":
        from pypdf import PdfReader

        try:
            reader = PdfReader(BytesIO(content))
            if reader.is_encrypted:
                raise ValueError("Encrypted PDFs are not supported.")
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception as exc:
            raise ValueError("Could not extract PDF text. Use an unencrypted, text-based PDF.") from exc
        if not text.strip():
            raise ValueError("PDF contains no extractable text; scanned documents require OCR.")
    else:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("Text files must be UTF-8 encoded.") from exc
    if not text.strip():
        raise ValueError("File contains no usable text.")

    schema_id = "schema_" + uuid4().hex
    file_id = "file_" + uuid4().hex
    parsed = Phase1Parser.parse_document(text, source_id, filename, mime_type)
    canonical = SchemaExtractor.extract_schema(
        source_id, schema_id, filename, mime_type, parsed["fragments"]
    )
    schema = {
        "schema_id": schema_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "compatible_dbs": [db.value for db in canonical.compatible_dbs],
        "fields": [
            {"name": f.name, "path": f.path, "type": f.type,
             "nullable": f.nullable, "confidence": f.confidence}
            for f in canonical.fields
        ],
    }
    records = [
        {"record_id": f"{schema_id}_{idx}", "fragment_type": fragment["type"],
         "text": fragment["content"], "offset": fragment["start_offset"],
         "confidence": fragment["confidence"], "length": fragment["content_length"]}
        for idx, fragment in enumerate(parsed["fragments"], 1)
    ]
    if not records:
        records = [{"record_id": f"{schema_id}_1", "fragment_type": "text_block",
                    "text": text, "offset": 0, "confidence": 0.95, "length": len(text)}]
    return {
        "source_id": source_id, "file_id": file_id, "schema_id": schema_id,
        "schema": schema, "canonical_schema": canonical, "parse_result": parsed,
        "records": records,
    }


def history_entry(schema, previous=None):
    def fields_by_path(value):
        return {f["path"]: (f["type"], f["nullable"])
                for f in (value or {}).get("fields", [])}

    current = fields_by_path(schema)
    old = fields_by_path(previous)
    return {
        **schema,
        "diff_summary": {
            "added_fields": len(current.keys() - old.keys()),
            "removed_fields": len(old.keys() - current.keys()),
            "modified_fields": sum(current[k] != old[k] for k in current.keys() & old.keys()),
        },
    }


def filter_records(records, query):
    words = query.casefold().split()
    if not words:
        return list(records)
    return [record for record in records
            if any(word in record.get("text", "").casefold() for word in words)]
