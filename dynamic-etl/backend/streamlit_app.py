"""
Intelligent Ingestion Engine - Streamlit Application
Optimized for performance and user experience
With Phase 0 - Sanity & Connectivity validation
With persistent local storage and download options
"""

import streamlit as st
import random
import string
from datetime import datetime
from typing import Any, Dict, List, Optional
import logging
from functools import lru_cache
from phase0_validation import Phase0Validator, EndpointContract, HealthCheck, SUPPORTED_MIME_TYPES
from phase1_parsing import Phase1Parser, FragmentExtractor, ExtractionMetrics, TestDataGenerator
from phase2_schema import SchemaExtractor, SchemaValidator, CanonicalSchema, TypeDetector
from local_storage import LocalStorageManager, FileExporter

# Initialize database
LocalStorageManager.initialize_db()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configure Streamlit
st.set_page_config(
    page_title="Intelligent Ingestion Engine",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={"About": "ETL v1.0 - Built with Streamlit"}
)

# Suppress browser console warnings
st.markdown("""
<script>
    // Suppress Vega-Lite console warnings
    const originalWarn = console.warn;
    console.warn = function(...args) {
        if (args[0]?.includes?.('LaTeX') || args[0]?.includes?.('Scale bindings')) {
            return;
        }
        originalWarn.apply(console, args);
    };
</script>
""", unsafe_allow_html=True)

# Custom CSS - Optimized
st.markdown("""
<style>
    * { box-sizing: border-box; }
    .main { padding-top: 1rem; }
    .stTabs [data-baseweb="tab-list"] button {
        font-size: 1rem;
        font-weight: 600;
        transition: all 0.2s ease;
    }
    .metric-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        padding: 1rem;
        border-radius: 0.5rem;
        margin: 0.5rem 0;
    }
    .success-card {
        background-color: #d1e7dd;
        border: 1px solid #badbcc;
        border-radius: 0.5rem;
        padding: 1rem;
    }
</style>
""", unsafe_allow_html=True)

# Initialize session state
if 'schemas' not in st.session_state:
    st.session_state.schemas = {}
if 'canonical_schemas' not in st.session_state:
    st.session_state.canonical_schemas = {}
if 'schema_history' not in st.session_state:
    st.session_state.schema_history = {}
if 'records' not in st.session_state:
    st.session_state.records = {}
if 'current_source' not in st.session_state:
    st.session_state.current_source = None
if 'parse_results' not in st.session_state:
    st.session_state.parse_results = {}


@lru_cache(maxsize=1)
def _get_char_set() -> str:
    """Cache character set for ID generation."""
    return string.ascii_lowercase + string.digits


def _generate_id(prefix: str) -> str:
    """Return a short deterministic-looking identifier."""
    chars = _get_char_set()
    token = ''.join(random.choices(chars, k=6))
    return f'{prefix}_{token}'


def process_upload(source_id: str, file_content: bytes, filename: str, mime_type: str) -> Dict[str, Any]:
    """Process uploaded file with Phase 0 validation and Phase 1 parsing."""
    
    # Phase 0: Validate upload contract
    validation = Phase0Validator.validate_upload_contract(
        source_id, filename, file_content, mime_type
    )
    
    if not validation["contract_met"]:
        raise ValueError(f"Upload contract validation failed: {', '.join(validation['errors'])}")
    
    # Validation
    source_id = source_id.strip()
    if not source_id or len(source_id) > 100:
        raise ValueError('source_id must be 1-100 characters.')
    
    if not filename or len(filename) > 200:
        raise ValueError('filename is invalid.')
    
    if len(file_content) == 0:
        raise ValueError('file cannot be empty.')
    
    max_size = 10_000_000  # 10MB limit
    if len(file_content) > max_size:
        raise ValueError(f'file size exceeds {max_size / 1_000_000:.0f}MB limit.')
    
    # Process file
    text = file_content.decode('utf-8', errors='ignore') or '(binary content)'
    generated_at = datetime.utcnow().isoformat()
    schema_id = _generate_id('schema')
    file_id = _generate_id('file')
    
    file_size_mb = len(file_content) / 1_000_000
    logger.info(f'Processing: source_id={source_id}, file={filename}, size={file_size_mb:.2f}MB')
    
    # Phase 1: Parse document and extract fragments
    parse_result = Phase1Parser.parse_document(
        text=text,
        source_id=source_id,
        filename=filename,
        mime_type=mime_type,
        apply_ocr=False  # Set to True for PDF OCR processing
    )
    
    # Phase 2: Extract canonical schema from fragments
    fragments = parse_result.get('fragments', [])
    canonical_schema = SchemaExtractor.extract_schema(
        source_id=source_id,
        schema_id=schema_id,
        filename=filename,
        mime_type=mime_type,
        fragments=fragments
    )
    
    # Store canonical schema
    st.session_state.canonical_schemas[source_id] = canonical_schema
    st.session_state.parse_results[source_id] = parse_result
    
    # Create traditional schema for backward compatibility
    fields = [
        {'name': 'title', 'path': '$.metadata.title', 'type': 'string', 'nullable': False, 'confidence': 0.94},
        {'name': 'author', 'path': '$.metadata.author', 'type': 'string', 'nullable': True, 'confidence': 0.76},
        {'name': 'content', 'path': '$.content.body', 'type': 'text', 'nullable': False, 'confidence': 0.89},
    ]
    
    schema = {
        'schema_id': schema_id,
        'generated_at': generated_at,
        'compatible_dbs': ['PostgreSQL', 'MongoDB'],
        'fields': fields,
    }
    
    st.session_state.schemas[source_id] = schema
    
    # Store history
    history_entry = {
        **schema,
        'diff_summary': {'added_fields': len(fields), 'removed_fields': 0, 'modified_fields': 0},
    }
    st.session_state.schema_history.setdefault(source_id, []).append(history_entry)
    
    # Create records from fragments
    sample_records = []
    for idx, fragment in enumerate(parse_result.get('fragments', [])[:20], start=1):
        sample_records.append({
            'record_id': f'{schema_id}_{idx}',
            'fragment_type': fragment.get('type', 'unknown'),
            'text': fragment.get('content', ''),
            'offset': fragment.get('start_offset', 0),
            'confidence': fragment.get('confidence', 0.0),
            'length': fragment.get('content_length', 0),
        })
    
    if not sample_records:
        snippet_lines = [line.strip() for line in text.splitlines() if line.strip()]
        for idx, chunk in enumerate(snippet_lines[:10], start=1):
            if len(chunk) > 0:
                sample_records.append({
                    'record_id': f'{schema_id}_{idx}',
                    'fragment_type': 'text_block',
                    'text': chunk,
                    'offset': 0,
                    'confidence': 0.95,
                    'length': len(chunk),
                })
    
    st.session_state.records[source_id] = sample_records
    
    # Save to persistent SQLite storage
    try:
        LocalStorageManager.save_upload(
            upload_id=file_id,
            source_id=source_id,
            filename=filename,
            mime_type=mime_type,
            content=file_content,
            file_size_mb=file_size_mb
        )
        LocalStorageManager.save_records(
            source_id=source_id,
            upload_id=file_id,
            records=sample_records
        )
        LocalStorageManager.save_schema(
            schema_id=schema_id,
            source_id=source_id,
            upload_id=file_id,
            schema=schema,
            canonical_schema=canonical_schema.to_dict()
        )
        logger.info(f'Successfully saved to persistent storage: {source_id}')
    except Exception as e:
        logger.error(f'Failed to save to persistent storage: {str(e)}')
        # Continue processing even if storage fails (non-critical)
    
    # Get parsed summary from Phase 1 parsing
    parsed_summary = parse_result['parsed_summary']
    
    return {
        'status': 'ok',
        'source_id': source_id,
        'file_id': file_id,
        'schema_id': schema_id,
        'parsed_fragments_summary': parsed_summary,
        'sample_records': sample_records,
        'extraction_metrics': parse_result['metrics'],
        'canonical_schema': canonical_schema.to_dict(),
    }


def query_records(source_id: str, query_text: str) -> tuple[List[Dict[str, Any]], int]:
    """Query records using natural language. Returns (filtered_records, total_count)."""
    records = st.session_state.records.get(source_id, [])
    if not records:
        raise ValueError(f'No records available for {source_id}')
    
    # Optimize: pre-compile query once
    query_lower = query_text.lower()
    query_words = [w for w in query_lower.split() if w]  # Remove empty strings
    
    if not query_words:
        return records, len(records)
    
    # Filter records: match any word in query
    filtered = [
        record for record in records
        if any(word in record.get('text', '').lower() for word in query_words)
    ]
    
    # Return all if no matches
    if not filtered:
        filtered = records
    
    logger.info(f'Query: source_id={source_id}, matched={len(filtered)}/{len(records)}')
    return filtered, len(records)


# Header
st.markdown("# 📊 Intelligent Ingestion Engine")
st.markdown("Upload, inspect schemas, and query data from one screen.")

# Info box
with st.container():
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("📂 Sources", len(st.session_state.schemas))
    with col2:
        st.metric("📝 Records", sum(len(r) for r in st.session_state.records.values()))
    with col3:
        st.metric("📈 Versions", sum(len(h) for h in st.session_state.schema_history.values()))

# Main tabs
# Main tabs
tab1, tab2, tab3, tab4, tab5, tab6, tab7, tab8 = st.tabs(["📤 Upload", "📋 Schema", "📝 Records", "📈 History", "❓ Query", "🔍 Phase 0", "🔬 Phase 1", "📊 Phase 2"])

# TAB 1: Upload
with tab1:
    st.subheader("Upload & Parse File")
    
    col1, col2 = st.columns([1, 1])
    
    with col1:
        source_id = st.text_input(
            "Source ID",
            value="sample",
            placeholder="e.g., site_abc",
            help="Unique identifier for this data source"
        )
    
    with col2:
        uploaded_file = st.file_uploader(
            "Select File",
            type=["txt", "pdf", "csv", "json"],
            accept_multiple_files=False,
            help="Upload a text, PDF, CSV, or JSON file"
        )
    
    # Display supported MIME types
    with st.expander("ℹ️ Supported File Types & MIME Types"):
        mime_types = list(SUPPORTED_MIME_TYPES)
        st.write(f"**Supported MIME Types:** {', '.join(mime_types)}")
        st.write("**Max File Size:** 10MB")
        st.write("**Phase 0 Validation:** MIME type, Content signature, File size")
    
    if st.button("Upload & Parse", use_container_width=True, type="primary"):
        if not source_id:
            st.error("❌ Please enter a source ID")
        elif not uploaded_file:
            st.error("❌ Please select a file")
        else:
            try:
                with st.spinner("⏳ Processing file..."):
                    # Determine MIME type
                    mime_type_map = {
                        'txt': 'text/plain',
                        'pdf': 'application/pdf',
                        'csv': 'text/csv',
                        'json': 'application/json',
                    }
                    ext = uploaded_file.name.split('.')[-1].lower()
                    mime_type = mime_type_map.get(ext, 'application/octet-stream')
                    
                    result = process_upload(
                        source_id,
                        uploaded_file.read(),
                        uploaded_file.name,
                        mime_type
                    )
                
                st.success("✅ File uploaded and validated with Phase 0 checks!")
                st.session_state.current_source = source_id
                
            except ValueError as e:
                st.error(f"❌ Error: {str(e)}")
            except Exception as e:
                st.error(f"❌ Unexpected error: {str(e)}")
                logger.error(f"Upload error: {e}")


# TAB 2: Schema
with tab2:
    st.subheader("Schema Information")
    
    if st.session_state.schemas:
        source_id = st.selectbox(
            "Select Source ID",
            options=list(st.session_state.schemas.keys()),
            key="schema_source"
        )
        
        if source_id:
            schema = st.session_state.schemas[source_id]
            
            col1, col2 = st.columns(2)
            with col1:
                st.metric("Schema ID", schema['schema_id'])
            with col2:
                st.metric("Generated", schema['generated_at'][:10])
            
            st.subheader("Compatible Databases")
            st.write(", ".join(schema['compatible_dbs']))
            
            st.subheader("Fields")
            st.dataframe(
                schema['fields'],
                use_container_width=True,
                hide_index=True
            )
            
            # Download button for schema JSON
            st.markdown("---")
            st.subheader("📥 Export Schema")
            try:
                json_data, json_filename = FileExporter.export_schema_json(
                    schema, source_id, schema_type="traditional"
                )
                st.download_button(
                    label="📋 Download as JSON",
                    data=json_data,
                    file_name=json_filename,
                    mime="application/json",
                    key=f"download_traditional_schema_{source_id}"
                )
            except Exception as e:
                st.error(f"Schema export failed: {str(e)}")
    else:
        st.info("📌 No schemas yet. Upload a file first.")


# TAB 3: Records
with tab3:
    st.subheader("Records Preview")
    
    if st.session_state.records:
        source_id = st.selectbox(
            "Select Source ID",
            options=list(st.session_state.records.keys()),
            key="records_source"
        )
        
        if source_id:
            records = st.session_state.records[source_id]
            
            col1, col2 = st.columns(2)
            with col1:
                st.metric("Total Records", len(records))
            
            limit = st.slider("Show records", 1, min(len(records), 20), min(len(records), 10))
            
            st.dataframe(
                records[:limit],
                use_container_width=True,
                hide_index=True
            )
            
            # Download buttons for records
            st.markdown("---")
            st.subheader("📥 Export Records")
            
            col1, col2 = st.columns(2)
            
            with col1:
                try:
                    csv_data, csv_filename = FileExporter.export_records_csv(records, source_id)
                    st.download_button(
                        label="📊 Download as CSV",
                        data=csv_data,
                        file_name=csv_filename,
                        mime="text/csv",
                        key=f"download_csv_{source_id}"
                    )
                except Exception as e:
                    st.error(f"CSV export failed: {str(e)}")
            
            with col2:
                try:
                    json_data, json_filename = FileExporter.export_records_json(records, source_id)
                    st.download_button(
                        label="📋 Download as JSON",
                        data=json_data,
                        file_name=json_filename,
                        mime="application/json",
                        key=f"download_json_{source_id}"
                    )
                except Exception as e:
                    st.error(f"JSON export failed: {str(e)}")
    else:
        st.info("📌 No records yet. Upload a file first.")


# TAB 4: History
with tab4:
    st.subheader("Schema History")
    
    if st.session_state.schema_history:
        source_id = st.selectbox(
            "Select Source ID",
            options=list(st.session_state.schema_history.keys()),
            key="history_source"
        )
        
        if source_id:
            history = st.session_state.schema_history[source_id]
            
            st.metric("Total Versions", len(history))
            
            for idx, entry in enumerate(reversed(history), 1):
                with st.expander(f"Version {len(history) - idx + 1} - {entry['generated_at'][:10]}"):
                    col1, col2, col3 = st.columns(3)
                    with col1:
                        st.metric("Added Fields", entry['diff_summary']['added_fields'])
                    with col2:
                        st.metric("Removed Fields", entry['diff_summary']['removed_fields'])
                    with col3:
                        st.metric("Modified Fields", entry['diff_summary']['modified_fields'])
    else:
        st.info("📌 No records yet. Upload a file first.")


# TAB 6: Phase 0 - Sanity & Connectivity
with tab6:
    st.subheader("Phase 0 - Sanity & Connectivity")
    st.markdown("""
    Validates endpoints, MIME types, and content handling according to specification.
    """)
    
    # Health status
    health = HealthCheck.get_status()
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Status", health['status'].upper())
    with col2:
        st.metric("Phase", "0")
    with col3:
        st.metric("MIME Types", len(health['mime_types_supported']))
    with col4:
        st.metric("Max Upload", f"{health['max_upload_size_mb']}MB")
    
    st.divider()
    
    # Endpoint Contracts
    st.subheader("📋 Endpoint Contracts")
    contracts = EndpointContract.get_contracts()
    
    upload_contract = contracts['upload']
    with st.expander("POST /upload", expanded=True):
        st.write(f"**Content-Type:** {upload_contract['request']['content_type']}")
        st.write(f"**Status Code:** {upload_contract['response']['status_code']}")
        
        st.write("**Parameters:**")
        for param, details in upload_contract['request']['parameters'].items():
            st.write(f"- `{param}`: {details.get('description', '')}")
        
        st.write("**Response Schema:**")
        st.json(upload_contract['response']['schema'])
        
        st.write("**Error Codes:**")
        for code, msg in upload_contract['errors'].items():
            st.write(f"- `{code}`: {msg}")
    
    st.divider()
    
    # MIME Types supported
    st.subheader("✅ Supported MIME Types")
    cols = st.columns(2)
    mime_list = list(health['mime_types_supported'])
    for i, mime in enumerate(mime_list):
        with cols[i % 2]:
            st.write(f"✓ `{mime}`")
    
    st.divider()
    
    # Validation Test
    st.subheader("🧪 Validation Test")
    test_col1, test_col2 = st.columns(2)
    
    with test_col1:
        test_mime = st.selectbox(
            "Select MIME type to test",
            options=list(health['mime_types_supported'])
        )
    
    with test_col2:
        test_filename = st.text_input(
            "Test filename",
            value="test.pdf",
            help="Enter filename with extension"
        )
    
    if st.button("Validate Configuration", use_container_width=True):
        mime_valid, mime_msg = Phase0Validator.validate_mime_type(test_mime)
        ext_valid, ext_msg = Phase0Validator.validate_file_extension(test_filename)
        
        col1, col2 = st.columns(2)
        with col1:
            if mime_valid:
                st.success(f"✅ {mime_msg}")
            else:
                st.error(f"❌ {mime_msg}")
        
        with col2:
            if ext_valid:
                st.success(f"✅ {ext_msg}")
            else:
                st.error(f"❌ {ext_msg}")
        
        st.info(f"**Overall Status:** {'✅ PASS' if mime_valid and ext_valid else '❌ FAIL'}")


# TAB 5 continued
with tab5:
    st.subheader("Ask a Question")
    
    if st.session_state.records:
        source_id = st.selectbox(
            "Select Source ID",
            options=list(st.session_state.records.keys()),
            key="query_source"
        )
        
        query_text = st.text_area(
            "Natural Language Query",
            placeholder="Ask a question about this data...",
            height=100
        )
        
        if st.button("Run Query", use_container_width=True, type="primary"):
            if not query_text:
                st.error("❌ Please enter a query")
            else:
                try:
                    with st.spinner("⏳ Querying..."):
                        results, total = query_records(source_id, query_text)
                    
                    st.success("✅ Query executed successfully!")
                    
                    col1, col2 = st.columns(2)
                    with col1:
                        st.metric("Matched Results", len(results))
                    with col2:
                        st.metric("Total Records", total)
                    
                    st.subheader("Query Results")
                    st.dataframe(
                        results,
                        use_container_width=True,
                        hide_index=True,
                        height=300
                    )
                    
                except ValueError as e:
                    st.error(f"❌ Error: {str(e)}")
                except Exception as e:
                    st.error(f"❌ Query failed: {str(e)}")
                    logger.error(f"Query error: {e}")
    else:
        st.info("📌 No records yet. Upload a file first.")


# TAB 7: Phase 1 - Ingest & Parse Tests
with tab7:
    st.subheader("🔬 Phase 1 - Ingest & Parse Tests")
    st.write("Fragment detection, extraction metrics, and precision/recall validation")
    
    phase1_tab1, phase1_tab2, phase1_tab3 = st.tabs(["📊 Extraction Metrics", "🧪 Test Framework", "📈 Fragment Analysis"])
    
    # Phase 1 Tab 1: Extraction Metrics
    with phase1_tab1:
        st.write("**Extraction Metrics from Latest Upload**")
        
        if st.session_state.records:
            source_id = st.selectbox(
                "Select Source ID",
                options=list(st.session_state.records.keys()),
                key="phase1_source"
            )
            
            if source_id in st.session_state.schemas:
                schema = st.session_state.schemas[source_id]
                records = st.session_state.records[source_id]
                
                # Display metrics from records
                col1, col2, col3 = st.columns(3)
                
                json_count = sum(1 for r in records if r.get('fragment_type') == 'json_fragment')
                html_count = sum(1 for r in records if r.get('fragment_type') == 'html_table')
                csv_count = sum(1 for r in records if r.get('fragment_type') == 'csv_fragment')
                
                with col1:
                    st.metric("JSON Fragments", json_count)
                
                with col2:
                    st.metric("HTML Tables", html_count)
                
                with col3:
                    st.metric("CSV Fragments", csv_count)
                
                kv_count = sum(1 for r in records if r.get('fragment_type') == 'key_value_pair')
                text_count = sum(1 for r in records if r.get('fragment_type') == 'text_block')
                
                col1, col2, col3 = st.columns(3)
                
                with col1:
                    st.metric("K-V Pairs", kv_count)
                
                with col2:
                    st.metric("Text Blocks", text_count)
                
                with col3:
                    avg_confidence = sum(r.get('confidence', 0.0) for r in records) / len(records) if records else 0.0
                    st.metric("Avg Confidence", f"{avg_confidence:.2%}")
                
                st.subheader("Fragment Details")
                st.dataframe(
                    records,
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "record_id": st.column_config.TextColumn("ID", width="small"),
                        "fragment_type": st.column_config.TextColumn("Type"),
                        "offset": st.column_config.NumberColumn("Offset", format="%d"),
                        "confidence": st.column_config.NumberColumn("Confidence", format="%.2%"),
                        "length": st.column_config.NumberColumn("Length"),
                    }
                )
        else:
            st.info("📌 No records yet. Upload a file first.")
    
    # Phase 1 Tab 2: Test Framework
    with phase1_tab2:
        st.write("**Tier A/B/C Test Framework**")
        st.write("Predefined test sets for validating extraction accuracy")
        
        tier = st.selectbox(
            "Select Test Tier",
            options=["Tier A (Simple)", "Tier B (Mixed)", "Tier C (Complex)"],
            key="test_tier"
        )
        
        test_data = TestDataGenerator.get_all_test_data()
        
        tier_key = {
            "Tier A (Simple)": "tier_a",
            "Tier B (Mixed)": "tier_b",
            "Tier C (Complex)": "tier_c",
        }[tier]
        
        test = test_data[tier_key]
        
        st.write(f"**{test['name'].replace('_', ' ').title()}**")
        st.write(f"_{test['description']}_")
        
        # Show ground truth expectations
        st.subheader("Ground Truth Expectations")
        cols = st.columns(5)
        gt = test['ground_truth']
        
        with cols[0]:
            st.metric("JSON", gt['json_fragments'])
        with cols[1]:
            st.metric("HTML", gt['html_tables'])
        with cols[2]:
            st.metric("CSV", gt['csv_fragments'])
        with cols[3]:
            st.metric("K-V", gt['kv_pairs'])
        with cols[4]:
            st.metric("Text", gt['text_blocks'])
        
        # Test content
        with st.expander("📄 View Test Content"):
            st.text(test['content'][:500])
        
        # Run test
        if st.button("Run Test & Extract Fragments", use_container_width=True, type="primary"):
            with st.spinner("⏳ Parsing test content..."):
                try:
                    parse_result = Phase1Parser.parse_document(
                        text=test['content'],
                        source_id="test_" + tier_key,
                        filename=f"test_{tier_key}.txt",
                        mime_type="text/plain",
                        apply_ocr=False
                    )
                    
                    extracted = parse_result['parsed_summary']
                    metrics = parse_result['metrics']
                    
                    st.success("✅ Test completed!")
                    
                    # Compare results
                    st.subheader("Results vs Ground Truth")
                    
                    comparison_data = {
                        "Fragment Type": ["JSON", "HTML", "CSV", "K-V", "Text"],
                        "Expected": [
                            gt['json_fragments'],
                            gt['html_tables'],
                            gt['csv_fragments'],
                            gt['kv_pairs'],
                            gt['text_blocks']
                        ],
                        "Extracted": [
                            extracted['json_fragments'],
                            extracted['html_tables'],
                            extracted['csv_fragments'],
                            extracted['kv_pairs'],
                            extracted['text_blocks']
                        ],
                    }
                    
                    df_comparison = st.dataframe(comparison_data, use_container_width=True)
                    
                    # Show metrics
                    st.subheader("Extraction Quality Metrics")
                    cols = st.columns(4)
                    
                    with cols[0]:
                        st.metric("Total Fragments", metrics['total_fragments'])
                    with cols[1]:
                        st.metric("Precision", f"{metrics.get('precision', 0):.2%}")
                    with cols[2]:
                        st.metric("Recall", f"{metrics.get('recall', 0):.2%}")
                    with cols[3]:
                        st.metric("F1 Score", f"{metrics.get('f1_score', 0):.3f}")
                    
                    st.subheader("Confidence by Fragment Type")
                    by_type = metrics.get('by_type', {})
                    for ftype, fmetrics in by_type.items():
                        st.write(f"- **{ftype}**: {fmetrics['count']} detected (avg confidence: {fmetrics['average_confidence']:.2%})")
                    
                except Exception as e:
                    st.error(f"❌ Test failed: {str(e)}")
                    logger.error(f"Test error: {e}")
    
    # Phase 1 Tab 3: Fragment Analysis
    with phase1_tab3:
        st.write("**Fragment Offset Analysis**")
        st.write("Detailed location and confidence tracking for extracted fragments")
        
        if st.session_state.records:
            source_id = st.selectbox(
                "Select Source ID",
                options=list(st.session_state.records.keys()),
                key="phase1_analysis_source"
            )
            
            records = st.session_state.records[source_id]
            
            if records:
                # Fragment type distribution
                st.subheader("Fragment Type Distribution")
                
                fragment_counts = {}
                for r in records:
                    ftype = r.get('fragment_type', 'unknown')
                    fragment_counts[ftype] = fragment_counts.get(ftype, 0) + 1
                
                # Display counts as text instead of chart
                for ftype, count in fragment_counts.items():
                    st.write(f"• **{ftype}**: {count}")
                
                # Confidence distribution
                st.subheader("Confidence Distribution")
                
                confidence_scores = [r.get('confidence', 0.0) for r in records]
                if confidence_scores:
                    avg_conf = sum(confidence_scores) / len(confidence_scores)
                    st.write(f"**Average Confidence:** {avg_conf:.2%}")
                    st.write(f"**Min Confidence:** {min(confidence_scores):.2%}")
                    st.write(f"**Max Confidence:** {max(confidence_scores):.2%}")
                
                # Offset analysis
                st.subheader("Fragment Location Analysis")
                
                offset_data = {
                    "Record": [r.get('record_id', '') for r in records],
                    "Type": [r.get('fragment_type', '') for r in records],
                    "Offset": [r.get('offset', 0) for r in records],
                    "Length": [r.get('length', 0) for r in records],
                    "Confidence": [f"{r.get('confidence', 0):.2%}" for r in records],
                }
                
                st.dataframe(offset_data, use_container_width=True, hide_index=True)
            else:
                st.info("📌 No fragments extracted yet.")
        else:
            st.info("📌 No records yet. Upload a file first.")


# TAB 8: Phase 2 - Schema Extraction & Validation
with tab8:
    st.subheader("📊 Phase 2 - Schema Extraction & Validation")
    st.write("Canonical schema representation with database compatibility verification")
    
    phase2_tab1, phase2_tab2, phase2_tab3, phase2_tab4 = st.tabs(
        ["📋 Canonical Schema", "🗄️ SQL DDL", "📄 NoSQL Schema", "✅ Validation"]
    )
    
    # Phase 2 Tab 1: Canonical Schema
    with phase2_tab1:
        st.write("**GET /schema?source_id= endpoint simulation**")
        
        if st.session_state.canonical_schemas:
            source_id = st.selectbox(
                "Select Source ID",
                options=list(st.session_state.canonical_schemas.keys()),
                key="phase2_schema_source"
            )
            
            if source_id in st.session_state.canonical_schemas:
                schema = st.session_state.canonical_schemas[source_id]
                schema_dict = schema.to_dict()
                
                # Header info
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric("Schema ID", schema_dict['schema_id'][:12])
                with col2:
                    st.metric("Total Fields", schema_dict['total_fields'])
                with col3:
                    st.metric("Compatible DBs", len(schema_dict['compatible_dbs']))
                
                # Basic info
                st.subheader("Schema Metadata")
                st.json({
                    "schema_id": schema_dict['schema_id'],
                    "generated_at": schema_dict['generated_at'],
                    "source_file": schema_dict['source_file'],
                    "mime_type": schema_dict['mime_type'],
                    "compatible_dbs": schema_dict['compatible_dbs'],
                })
                
                # Fields
                st.subheader("Fields")
                field_data = []
                for field in schema_dict['fields']:
                    field_data.append({
                        "Name": field['name'],
                        "Type": field['type'],
                        "Nullable": field['nullable'],
                        "Confidence": f"{field['confidence']:.0%}",
                        "Format": field.get('detected_format', '-'),
                        "Suggested Index": "✓" if field['suggested_index'] else "",
                    })
                
                st.dataframe(field_data, use_container_width=True, hide_index=True)
                
                # Detailed field info
                with st.expander("📌 Detailed Field Information"):
                    for field in schema_dict['fields']:
                        with st.expander(f"**{field['name']}** - {field['type']}"):
                            col1, col2 = st.columns(2)
                            with col1:
                                st.write(f"**Path:** {field['path']}")
                                st.write(f"**Nullable:** {field['nullable']}")
                                st.write(f"**Confidence:** {field['confidence']:.0%}")
                            with col2:
                                st.write(f"**Format:** {field.get('detected_format', 'None')}")
                                st.write(f"**Index:** {field['suggested_index']}")
                                st.write(f"**Example:** {field['example_value']}")
                            
                            if field.get('source_offsets'):
                                st.write("**Source Locations:**")
                                for offset in field['source_offsets']:
                                    st.write(f"- {offset['fragment_type']} @ line {offset['line_number']}")
                
                # Primary key candidates
                st.subheader("Primary Key Candidates")
                if schema_dict['primary_key_candidates']:
                    pk_data = []
                    for pk in schema_dict['primary_key_candidates']:
                        pk_data.append({
                            "Field": pk['field_name'],
                            "Score": f"{pk['score']:.0%}",
                            "Uniqueness": f"{pk['uniqueness_confidence']:.0%}",
                            "Reasons": ", ".join(pk['reasons']),
                        })
                    st.dataframe(pk_data, use_container_width=True, hide_index=True)
                else:
                    st.info("No primary key candidates identified")
                
                # Migration notes
                st.subheader("Migration Notes")
                for db, note in schema_dict['migration_notes'].items():
                    st.write(f"**{db}:** {note}")
                
                # Download button for canonical schema
                st.markdown("---")
                st.subheader("📥 Export Schema")
                try:
                    json_data, json_filename = FileExporter.export_schema_json(
                        schema_dict, source_id, schema_type="canonical"
                    )
                    st.download_button(
                        label="📋 Download as JSON",
                        data=json_data,
                        file_name=json_filename,
                        mime="application/json",
                        key=f"download_schema_json_{source_id}"
                    )
                except Exception as e:
                    st.error(f"Schema export failed: {str(e)}")
        else:
            st.info("📌 No schemas extracted yet. Upload a file first.")
    
    # Phase 2 Tab 2: SQL DDL
    with phase2_tab2:
        st.write("**SQL Data Definition Language Generation**")
        
        if st.session_state.canonical_schemas:
            col1, col2 = st.columns(2)
            
            with col1:
                source_id = st.selectbox(
                    "Select Source ID",
                    options=list(st.session_state.canonical_schemas.keys()),
                    key="phase2_sql_source"
                )
            
            with col2:
                db_type = st.selectbox(
                    "Select Database",
                    options=["postgresql", "mysql", "snowflake"],
                    key="phase2_sql_db"
                )
            
            if source_id in st.session_state.canonical_schemas:
                schema = st.session_state.canonical_schemas[source_id]
                
                # Map string to enum
                from phase2_schema import DatabaseProvider
                db_enum = DatabaseProvider(db_type)
                
                # Generate DDL
                ddl = SchemaValidator.generate_sql_ddl(schema, db_enum)
                
                st.subheader(f"DDL for {db_type.upper()}")
                st.code(ddl, language="sql")
                
                # Copy button
                col1, col2 = st.columns(2)
                with col1:
                    st.write("**Generated DDL is ready for:**")
                    st.write("- ✅ Direct execution in your database")
                    st.write("- ✅ Version control integration")
                    st.write("- ✅ Infrastructure as Code tools")
                
                with col2:
                    st.write("**Type mapping applied:**")
                    st.write("- UUID → UUID/VARCHAR")
                    st.write("- DATE → DATE (ISO8601)")
                    st.write("- DATETIME → TIMESTAMP")
                    st.write("- Complex types → JSON")
                
                # Download button for SQL DDL
                st.markdown("---")
                st.subheader("📥 Export SQL DDL")
                try:
                    sql_data, sql_filename = FileExporter.export_ddl_sql(
                        ddl, source_id, database=db_type
                    )
                    st.download_button(
                        label=f"💾 Download {db_type.upper()} DDL",
                        data=sql_data,
                        file_name=sql_filename,
                        mime="text/plain",
                        key=f"download_sql_{source_id}_{db_type}"
                    )
                except Exception as e:
                    st.error(f"SQL export failed: {str(e)}")
        else:
            st.info("📌 No schemas extracted yet. Upload a file first.")
    
    # Phase 2 Tab 3: NoSQL Schema
    with phase2_tab3:
        st.write("**MongoDB Collection Schema Validation**")
        
        if st.session_state.canonical_schemas:
            source_id = st.selectbox(
                "Select Source ID",
                options=list(st.session_state.canonical_schemas.keys()),
                key="phase2_nosql_source"
            )
            
            if source_id in st.session_state.canonical_schemas:
                schema = st.session_state.canonical_schemas[source_id]
                
                # Generate MongoDB schema
                mongo_schema = SchemaValidator.generate_mongodb_schema(schema)
                
                st.subheader("MongoDB JSON Schema")
                st.json(mongo_schema)
                
                # Type mappings
                st.subheader("NoSQL Type Mapping")
                type_mapping = []
                for field in schema.fields:
                    nosql_type, format_hint = TypeDetector.map_to_nosql(
                        field.type, 
                        field.detected_format
                    )
                    type_mapping.append({
                        "Field": field.name,
                        "Base Type": field.type,
                        "NoSQL Type": nosql_type.value,
                        "Format": format_hint or "-",
                        "Example": str(field.example_value)[:30] if field.example_value else "-",
                    })
                
                st.dataframe(type_mapping, use_container_width=True, hide_index=True)
                
                # Download button for MongoDB schema
                st.markdown("---")
                st.subheader("📥 Export MongoDB Schema")
                try:
                    mongo_json_data, mongo_json_filename = FileExporter.export_schema_json(
                        mongo_schema, source_id, schema_type="mongodb"
                    )
                    st.download_button(
                        label="📄 Download as JSON",
                        data=mongo_json_data,
                        file_name=mongo_json_filename,
                        mime="application/json",
                        key=f"download_mongodb_schema_{source_id}"
                    )
                except Exception as e:
                    st.error(f"MongoDB schema export failed: {str(e)}")
        else:
            st.info("📌 No schemas extracted yet. Upload a file first.")
    
    # Phase 2 Tab 4: Validation
    with phase2_tab4:
        st.write("**Schema Representation Validation**")
        
        if st.session_state.canonical_schemas:
            source_id = st.selectbox(
                "Select Source ID",
                options=list(st.session_state.canonical_schemas.keys()),
                key="phase2_validation_source"
            )
            
            if source_id in st.session_state.canonical_schemas:
                schema = st.session_state.canonical_schemas[source_id]
                
                # Validate schema
                validation_results = SchemaValidator.validate_schema_representation(schema)
                
                # Overall status
                if validation_results['valid']:
                    st.success("✅ Schema is in canonical form")
                else:
                    st.error("❌ Schema validation failed")
                
                # Checks
                if validation_results['checks']:
                    st.subheader("✓ Validation Checks Passed")
                    for check in validation_results['checks']:
                        st.write(f"- {check}")
                
                # Warnings
                if validation_results['warnings']:
                    st.subheader("⚠️ Warnings")
                    for warning in validation_results['warnings']:
                        st.warning(warning)
                
                # Errors
                if validation_results['errors']:
                    st.subheader("❌ Errors")
                    for error in validation_results['errors']:
                        st.error(error)
                
                # Database compatibility check
                st.subheader("Database Compatibility Verification")
                
                col1, col2 = st.columns(2)
                
                with col1:
                    st.write("**Compatible Databases:**")
                    for db in schema.compatible_dbs:
                        st.write(f"✅ {db.value}")
                
                with col2:
                    st.write("**Compatibility Status:**")
                    st.metric("Fields Validated", schema.total_fields)
                    st.metric("Type Mappings", len(schema.fields) * 2)
        else:
            st.info("📌 No schemas extracted yet. Upload a file first.")


# Footer
st.divider()
col1, col2, col3 = st.columns(3)
with col1:
    st.caption("🚀 Version 1.0")
with col2:
    st.caption("💾 Streamlit-Powered")
with col3:
    st.caption(f"📅 {datetime.now().strftime('%Y-%m-%d')}")
