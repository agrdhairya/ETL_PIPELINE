"""
Local Storage Manager
Handles persistent storage of input data, output schemas
"""

import sqlite3
import json
import csv
import os
from pathlib import Path
from contextlib import closing
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class LocalStorageManager:
    """Manages persistent local storage using SQLite"""
    
    DB_PATH = Path(os.environ.get(
        "ETL_DB_PATH", str(Path(__file__).resolve().parent / "data" / "etl_data.db")
    )).expanduser().resolve()
    
    @staticmethod
    def initialize_db():
        """Create database tables if they don't exist"""
        Path(LocalStorageManager.DB_PATH).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(LocalStorageManager.DB_PATH)
        cursor = conn.cursor()
        
        # Input uploads table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS uploads (
                id TEXT PRIMARY KEY,
                source_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                mime_type TEXT,
                file_content BLOB NOT NULL,
                uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                file_size_mb REAL
            )
        ''')
        
        # Records table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id TEXT NOT NULL,
                upload_id TEXT NOT NULL,
                record_data JSON NOT NULL,
                record_index INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (upload_id) REFERENCES uploads(id)
            )
        ''')
        
        # Schemas table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS schemas (
                id TEXT PRIMARY KEY,
                source_id TEXT NOT NULL,
                upload_id TEXT NOT NULL,
                schema_type TEXT,
                schema_data JSON NOT NULL,
                canonical_schema JSON,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (upload_id) REFERENCES uploads(id)
            )
        ''')
        
        # Schema history table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS schema_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id TEXT NOT NULL,
                schema_id TEXT NOT NULL,
                schema_data JSON NOT NULL,
                version INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Generated artifacts table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS artifacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id TEXT NOT NULL,
                schema_id TEXT NOT NULL,
                artifact_type TEXT,
                database_type TEXT,
                artifact_content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        conn.commit()
        conn.close()
        logger.info("Database initialized successfully")
    
    @staticmethod
    def save_processed_upload(result, filename, mime_type, content):
        """Save upload, records, and schema atomically or raise on failure."""
        source_id = result["source_id"]
        file_id = result["file_id"]
        schema_id = result["schema_id"]
        with closing(sqlite3.connect(LocalStorageManager.DB_PATH)) as conn, conn:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("""
                INSERT INTO uploads (id, source_id, filename, mime_type, file_content, file_size_mb)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (file_id, source_id, filename, mime_type, content, len(content) / 1_000_000))
            conn.executemany("""
                INSERT INTO records (source_id, upload_id, record_data, record_index)
                VALUES (?, ?, ?, ?)
            """, [(source_id, file_id, json.dumps(record), idx)
                  for idx, record in enumerate(result["records"])])
            conn.execute("""
                INSERT INTO schemas (id, source_id, upload_id, schema_type, schema_data, canonical_schema)
                VALUES (?, ?, ?, 'canonical', ?, ?)
            """, (schema_id, source_id, file_id, json.dumps(result["schema"]),
                  json.dumps(result["canonical_schema"].to_dict())))

    @staticmethod
    def load_sources() -> Dict[str, Any]:
        """Read every schema version and only the latest records for each source."""
        with closing(sqlite3.connect(LocalStorageManager.DB_PATH)) as conn:
            rows = conn.execute("""
                SELECT source_id, upload_id, schema_data, canonical_schema
                FROM schemas ORDER BY rowid
            """).fetchall()
            sources = {}
            for source_id, upload_id, schema_data, canonical in rows:
                source = sources.setdefault(source_id, {"versions": []})
                source["versions"].append(json.loads(schema_data))
                source["upload_id"] = upload_id
                source["canonical"] = json.loads(canonical) if canonical else None
            for source in sources.values():
                source["records"] = [
                    json.loads(row[0]) for row in conn.execute("""
                        SELECT record_data FROM records WHERE upload_id = ?
                        ORDER BY record_index
                    """, (source["upload_id"],))
                ]
            return sources

    @staticmethod
    def save_upload(upload_id: str, source_id: str, filename: str, mime_type: str, 
                   content: bytes, file_size_mb: float) -> bool:
        """Save uploaded file metadata and content"""
        try:
            conn = sqlite3.connect(LocalStorageManager.DB_PATH)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO uploads (id, source_id, filename, mime_type, file_content, file_size_mb)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (upload_id, source_id, filename, mime_type, content, file_size_mb))
            
            conn.commit()
            conn.close()
            logger.info(f"Saved upload: {upload_id}")
            return True
        except Exception as e:
            logger.error(f"Error saving upload: {e}")
            return False
    
    @staticmethod
    def save_records(source_id: str, upload_id: str, records: List[Dict[str, Any]]) -> bool:
        """Save extracted records"""
        try:
            conn = sqlite3.connect(LocalStorageManager.DB_PATH)
            cursor = conn.cursor()
            
            for idx, record in enumerate(records):
                cursor.execute('''
                    INSERT INTO records (source_id, upload_id, record_data, record_index)
                    VALUES (?, ?, ?, ?)
                ''', (source_id, upload_id, json.dumps(record), idx))
            
            conn.commit()
            conn.close()
            logger.info(f"Saved {len(records)} records for {source_id}")
            return True
        except Exception as e:
            logger.error(f"Error saving records: {e}")
            return False
    
    @staticmethod
    def save_schema(schema_id: str, source_id: str, upload_id: str, schema_data: Dict[str, Any],
                   canonical_schema: Optional[Dict[str, Any]] = None) -> bool:
        """Save schema and canonical schema"""
        try:
            conn = sqlite3.connect(LocalStorageManager.DB_PATH)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO schemas (id, source_id, upload_id, schema_type, schema_data, canonical_schema)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (schema_id, source_id, upload_id, 'canonical', 
                  json.dumps(schema_data), json.dumps(canonical_schema) if canonical_schema else None))
            
            conn.commit()
            conn.close()
            logger.info(f"Saved schema: {schema_id}")
            return True
        except Exception as e:
            logger.error(f"Error saving schema: {e}")
            return False
    
    @staticmethod
    def save_artifact(source_id: str, schema_id: str, artifact_type: str, 
                     database_type: str, content: str) -> bool:
        """Save generated artifact (DDL, schema, etc.)"""
        try:
            conn = sqlite3.connect(LocalStorageManager.DB_PATH)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO artifacts (source_id, schema_id, artifact_type, database_type, artifact_content)
                VALUES (?, ?, ?, ?, ?)
            ''', (source_id, schema_id, artifact_type, database_type, content))
            
            conn.commit()
            conn.close()
            logger.info(f"Saved artifact: {artifact_type} for {database_type}")
            return True
        except Exception as e:
            logger.error(f"Error saving artifact: {e}")
            return False
    
    @staticmethod
    def get_records(source_id: str) -> List[Dict[str, Any]]:
        """Retrieve records for a source"""
        try:
            conn = sqlite3.connect(LocalStorageManager.DB_PATH)
            cursor = conn.cursor()
            
            cursor.execute('''
                SELECT record_data FROM records WHERE source_id = ? ORDER BY record_index
            ''', (source_id,))
            
            rows = cursor.fetchall()
            conn.close()
            
            return [json.loads(row[0]) for row in rows]
        except Exception as e:
            logger.error(f"Error retrieving records: {e}")
            return []
    
    @staticmethod
    def get_schema(schema_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve schema"""
        try:
            conn = sqlite3.connect(LocalStorageManager.DB_PATH)
            cursor = conn.cursor()
            
            cursor.execute('''
                SELECT canonical_schema FROM schemas WHERE id = ?
            ''', (schema_id,))
            
            row = cursor.fetchone()
            conn.close()
            
            if row and row[0]:
                return json.loads(row[0])
            return None
        except Exception as e:
            logger.error(f"Error retrieving schema: {e}")
            return None
    
    @staticmethod
    def get_artifacts(source_id: str, schema_id: str) -> List[Dict[str, Any]]:
        """Retrieve all artifacts for a source/schema"""
        try:
            conn = sqlite3.connect(LocalStorageManager.DB_PATH)
            cursor = conn.cursor()
            
            cursor.execute('''
                SELECT artifact_type, database_type, artifact_content, created_at 
                FROM artifacts WHERE source_id = ? AND schema_id = ?
                ORDER BY created_at DESC
            ''', (source_id, schema_id))
            
            rows = cursor.fetchall()
            conn.close()
            
            return [
                {
                    'type': row[0],
                    'database': row[1],
                    'content': row[2],
                    'created_at': row[3]
                }
                for row in rows
            ]
        except Exception as e:
            logger.error(f"Error retrieving artifacts: {e}")
            return []
    
    @staticmethod
    def get_uploads(source_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieve uploads, optionally filtered by source_id"""
        try:
            conn = sqlite3.connect(LocalStorageManager.DB_PATH)
            cursor = conn.cursor()
            
            if source_id:
                cursor.execute('''
                    SELECT id, source_id, filename, mime_type, file_size_mb, uploaded_at
                    FROM uploads WHERE source_id = ? ORDER BY uploaded_at DESC
                ''', (source_id,))
            else:
                cursor.execute('''
                    SELECT id, source_id, filename, mime_type, file_size_mb, uploaded_at
                    FROM uploads ORDER BY uploaded_at DESC
                ''')
            
            rows = cursor.fetchall()
            conn.close()
            
            return [
                {
                    'id': row[0],
                    'source_id': row[1],
                    'filename': row[2],
                    'mime_type': row[3],
                    'file_size_mb': row[4],
                    'uploaded_at': row[5]
                }
                for row in rows
            ]
        except Exception as e:
            logger.error(f"Error retrieving uploads: {e}")
            return []


class FileExporter:
    """Export data to various file formats"""
    
    @staticmethod
    def export_records_csv(records: List[Dict[str, Any]], source_id: str) -> Tuple[bytes, str]:
        """Export records to CSV"""
        import io
        
        if not records:
            return b"", "error"
        
        output = io.StringIO()
        fieldnames = set()
        
        # Collect all fieldnames
        for record in records:
            fieldnames.update(record.keys())
        fieldnames = sorted(list(fieldnames))
        
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)
        
        filename = f"{source_id}_records_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        return output.getvalue().encode(), filename
    
    @staticmethod
    def export_records_json(records: List[Dict[str, Any]], source_id: str) -> Tuple[bytes, str]:
        """Export records to JSON"""
        data = {
            "source_id": source_id,
            "exported_at": datetime.now().isoformat(),
            "record_count": len(records),
            "records": records
        }
        
        filename = f"{source_id}_records_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        return json.dumps(data, indent=2).encode(), filename
    
    @staticmethod
    def export_schema_json(schema: Dict[str, Any], source_id: str, schema_type: str = "canonical") -> Tuple[bytes, str]:
        """Export schema to JSON"""
        filename = f"{source_id}_schema_{schema_type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        return json.dumps(schema, indent=2).encode(), filename
    
    @staticmethod
    def export_ddl_sql(ddl: str, source_id: str, database: str) -> Tuple[bytes, str]:
        """Export DDL to SQL file"""
        filename = f"{source_id}_ddl_{database}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.sql"
        return ddl.encode(), filename
    
    @staticmethod
    def export_all_artifacts(artifacts: List[Dict[str, Any]], source_id: str) -> Tuple[bytes, str]:
        """Export all artifacts to JSON"""
        data = {
            "source_id": source_id,
            "exported_at": datetime.now().isoformat(),
            "artifact_count": len(artifacts),
            "artifacts": artifacts
        }
        
        filename = f"{source_id}_all_artifacts_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        return json.dumps(data, indent=2).encode(), filename
