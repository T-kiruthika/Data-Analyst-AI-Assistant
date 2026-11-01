# ============================================================
# FILE: .\core\ingestor.py
# ============================================================
import os
import pandas as pd
import sqlite3
import json
import xml.etree.ElementTree as ET
import re

class UniversalIngestor:
    """
    Handles ingestion of various file formats and direct database structures
    to convert them into standard pandas DataFrames for the Swarm.
    """
    def __init__(self, data_dir="data/raw"):
        self.data_dir = data_dir
        self.blackboard = {} # Stores parsed dataframes

    def _detect_file_format(self, file_path):
        """
        Content Sniffer: Reads magic bytes and text patterns to determine the
        TRUE file format, overriding incorrect or disguised file extensions.
        """
        # 1. Check Magic Bytes for Binary Formats
        try:
            with open(file_path, 'rb') as f:
                header = f.read(32)

            if header.startswith(b'PAR1'):
                return '.parquet'
            elif header.startswith(b'SQLite format 3\x00'):
                return '.sqlite'
            elif header.startswith(b'PK\x03\x04'):
                return '.xlsx'  # ZIP archive format (Excel)
            elif header.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'):
                return '.xls'   # Legacy Excel
        except Exception as e:
            pass

        # 2. Check Text Signatures for Plaintext Formats
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read(4096).strip()

            if content.startswith('{') or content.startswith('['):
                return '.json'
            elif content.startswith('<'):
                return '.xml'
            elif re.search(r'(CREATE\s+TABLE|INSERT\s+INTO|SELECT\s+.*FROM)', content, re.IGNORECASE):
                return '.sql'

            # Distinguish between CSV and TSV by analyzing the first row's delimiters
            first_line = content.split('\n')[0]
            if '\t' in first_line and ',' not in first_line:
                return '.txt'  # We map .txt to TSV processing
            else:
                return '.csv'

        except UnicodeDecodeError:
            pass # It's a binary file we couldn't identify

        # 3. Fallback to extension if sniffing fails
        return os.path.splitext(file_path)[1].lower()

    def ingest_file(self, file_path):
        """Routes the file to the correct parsing engine based on actual content."""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Cannot find file: {file_path}")

        file_name = os.path.basename(file_path)

        actual_ext = self._detect_file_format(file_path)

        try:
            if actual_ext == '.csv':
                self.blackboard[file_name] = pd.read_csv(file_path)
            elif actual_ext in ['.xls', '.xlsx']:
                self.blackboard[file_name] = self._handle_excel(file_path)
            elif actual_ext == '.json':
                self.blackboard[file_name] = self._handle_json(file_path)
            elif actual_ext == '.parquet':
                self.blackboard[file_name] = pd.read_parquet(file_path)
            elif actual_ext == '.txt':
                # Assuming tab-separated for text logs based on our generator
                self.blackboard[file_name] = pd.read_csv(file_path, sep='\t')
            elif actual_ext == '.xml':
                self.blackboard[file_name] = self._handle_xml(file_path)
            elif actual_ext in ['.sqlite', '.db']:
                self.blackboard[file_name] = self._handle_sqlite(file_path)
            elif actual_ext == '.sql':
                # --- UPDATED: SQL Interceptor ---
                self.blackboard[file_name] = self._handle_sql_dump(file_path)
            else:
                raise ValueError(f"Unsupported true file format detected: {actual_ext}")

            # Print feedback showing if it was disguised
            original_ext = os.path.splitext(file_path)[1].lower()
            if original_ext != actual_ext:
                print(f"[Content Sniffer] Disguised file detected! {file_name} is actually {actual_ext}. Parsing correctly...")
            else:
                print(f" Successfully ingested: {file_name}")
            return True

        except Exception as e:
            print(f" Error ingesting {file_name}: {str(e)}")
            return False

    def _handle_excel(self, file_path):
        """Reads all sheets from an Excel file into a dictionary of DataFrames."""
        xls = pd.ExcelFile(file_path)
        sheets = {}
        for sheet_name in xls.sheet_names:
            sheets[sheet_name] = pd.read_excel(file_path, sheet_name=sheet_name)
        return sheets

    def _handle_json(self, file_path):
        """Handles nested JSON by flattening it."""
        with open(file_path, 'r') as f:
            data = json.load(f)
        # Flatten nested dictionaries (like personal_info in our test)
        return pd.json_normalize(data)

    def _handle_xml(self, file_path):
        """Parses XML into a flat DataFrame."""
        try:
            # Pandas built-in XML reader is usually sufficient
            return pd.read_xml(file_path)
        except Exception:
            # Fallback for complex XML structures
            tree = ET.parse(file_path)
            root = tree.getroot()
            all_records = []
            for child in root:
                record = {}
                for subchild in child:
                    record[subchild.tag] = subchild.text
                all_records.append(record)
            return pd.DataFrame(all_records)

    def _handle_sqlite(self, file_path):
        """Connects to a SQLite DB and extracts all tables."""
        conn = sqlite3.connect(file_path)
        # Get all table names
        query = "SELECT name FROM sqlite_master WHERE type='table';"
        tables = pd.read_sql_query(query, conn)['name'].tolist()

        db_data = {}
        for table in tables:
            db_data[table] = pd.read_sql_query(f"SELECT * FROM {table}", conn)

        conn.close()
        return db_data

    def _handle_sql_dump(self, file_path):
        """
        --- UPDATED SQL INTERCEPTOR ---
        Parses a .sql text dump file by loading it into an in-memory SQLite database,
        executing a SELECT *, and extracting the resulting table as a clean Pandas dataframe.
        """
        with open(file_path, 'r', encoding='utf-8') as f:
            sql_script = f.read()

        # Sanitize MySQL/PostgreSQL specific syntax to work in SQLite in-memory
        sql_script = re.sub(r'ENGINE=InnoDB.*?;', ';', sql_script, flags=re.IGNORECASE)
        sql_script = re.sub(r'CHARACTER SET.*?;', ';', sql_script, flags=re.IGNORECASE)
        sql_script = re.sub(r'AUTO_INCREMENT', '', sql_script, flags=re.IGNORECASE)

        conn = sqlite3.connect(':memory:')
        try:
            # Execute the sanitized SQL script to build the tables in memory
            conn.executescript(sql_script)

            # Fetch the newly created table(s)
            query = "SELECT name FROM sqlite_master WHERE type='table';"
            tables = pd.read_sql_query(query, conn)['name'].tolist()

            if not tables:
                return pd.DataFrame() # Empty if no tables created

            # If multiple tables exist, return a dict. If one, return the DF directly.
            if len(tables) > 1:
                return {table: pd.read_sql_query(f"SELECT * FROM {table}", conn) for table in tables}
            else:
                return pd.read_sql_query(f"SELECT * FROM {tables[0]}", conn)

        except sqlite3.Error as e:
            print(f"[SQL Interceptor] SQLite conversion failed: {e}")
            return pd.DataFrame()
        finally:
            conn.close()
