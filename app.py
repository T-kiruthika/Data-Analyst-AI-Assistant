# ============================================================
# FILE: app.py
# ============================================================
import os
import sys
import shutil
import pandas as pd
import numpy as np
import sqlite3
import json
import time
import re
import unicodedata
import logging
from datetime import datetime
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename

# --- 1. ENTERPRISE LOGGER & PRINT INTERCEPTOR ---
system_logger = logging.getLogger("AnalystSwarm")
system_logger.setLevel(logging.INFO)

# Prevent the Flask reloader from duplicating logs by checking if handlers already exist
if not system_logger.hasHandlers():
    log_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')

    file_handler = logging.FileHandler("swarm_system.log", encoding="utf-8")
    file_handler.setFormatter(log_formatter)

    console_handler = logging.StreamHandler(sys.__stdout__)
    console_handler.setFormatter(log_formatter)

    system_logger.addHandler(file_handler)
    system_logger.addHandler(console_handler)

# Intercept all normal print() statements and route them to the log file
class PrintToLogger:
    def write(self, message):
        if message.strip():  # Ignore empty blank lines
            system_logger.info(message.strip())
    def flush(self):
        pass

# Activate the interceptor
sys.stdout = PrintToLogger()
# ------------------------------------------------

try:
    import chromadb
    HAS_CHROMADB = True
except ImportError:
    HAS_CHROMADB = False
    print("[Initialization Warning] ChromaDB not found. Vector Scout & Semantic Cache disabled. Run `pip install chromadb`.")

from utils.swarm_manager import SwarmManager
from core.cleaner import DeterministicEngine
from core.matrix_splitter import MatrixSplitter
from core.ingestor import UniversalIngestor
from core.validator import DataQualityValidator
from task_queue import TaskQueue
from core.analyst import AnalysisAgent

# --- INITIALIZE ISOLATED WORKSPACE ---
app = Flask(__name__)
CORS(app)

try:
    swarm = SwarmManager()
except Exception as e:
    print(f"[Initialization Error] Failed to load SwarmManager. Check your .env file: {e}")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# SYSTEM ISOLATION: Dedicated staging and processing directories
SYSTEM_WORKSPACE = os.path.join(BASE_DIR, 'system_workspace')
UPLOAD_DIR = os.path.join(SYSTEM_WORKSPACE, 'uploads_staging')
PROCESSED_DIR = os.path.join(SYSTEM_WORKSPACE, 'processed_ready')
AUDIT_DIR = os.path.join(SYSTEM_WORKSPACE, 'audit_logs')

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(PROCESSED_DIR, exist_ok=True)
os.makedirs(AUDIT_DIR, exist_ok=True)

ALLOWED_EXTENSIONS = {'csv', 'xlsx', 'xls', 'json', 'parquet', 'sqlite', 'db', 'txt', 'xml', 'sql'}

from core.registry import GLOBAL_REGISTRY, GLOBAL_FULL_REGISTRY, GLOBAL_TOOL_NAMES

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def safe_parse_recipe(recipe_obj):
    if isinstance(recipe_obj, dict):
        return recipe_obj
    if isinstance(recipe_obj, str):
        try:
            clean_str = recipe_obj.replace("```json", "").replace("```", "").strip()
            json_match = re.search(r'\{[\s\S]*\}', clean_str)
            if json_match:
                clean_str = json_match.group(0)
            return json.loads(clean_str)
        except Exception:
            return None
    return None

def create_backup(target_path):
    """Creates a .bak file to support the Undo Stack, and wipes the diagnostic cache."""
    try:
        backup_path = f"{target_path}.bak"
        shutil.copy2(target_path, backup_path)

        filename = os.path.basename(target_path)
        safe_base = os.path.splitext(filename)[0].replace("full_cleaned_", "")
        diag_cache_path = os.path.join(AUDIT_DIR, safe_base, "diagnostic_cache.json")
        if os.path.exists(diag_cache_path):
            os.remove(diag_cache_path)
    except Exception as e:
        print(f"[Undo Stack] Failed to create backup for {target_path}: {e}")

def log_manual_audit(filename, entry):
    """Seamlessly appends manual UI edits to the central forensic JSON audit trail."""
    safe_base = os.path.splitext(filename)[0]
    audit_path = os.path.join(AUDIT_DIR, f"audit_log_{safe_base}.json")
    try:
        if os.path.exists(audit_path):
            with open(audit_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        else:
            data = {"file": filename, "audit_trail": []}

        if "audit_trail" not in data:
            data["audit_trail"] = []

        data["audit_trail"].append(entry)

        with open(audit_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4)
    except Exception as e:
        print(f"[Audit Engine] Failed to log manual edit: {e}")

import threading

# --- BACKGROUND QUEUE WORKER FOR HITL ---
def process_hitl_queue():
    """Runs continuously in the background to execute human-approved recipes."""
    time.sleep(2)
    engine = DeterministicEngine(output_dir=PROCESSED_DIR, workspace_dir=UPLOAD_DIR, audit_dir=AUDIT_DIR, swarm=swarm)

    while True:
        try:
            queue = TaskQueue(db_path=os.path.join(SYSTEM_WORKSPACE, "task_queue.db"))
            job = queue.get_next_hitl_file()

            if job:
                filename, task_str = job
                raw_filepath = os.path.join(UPLOAD_DIR, filename)
                print(f"\n[Background Worker] Processing approved HITL tasks for {filename}...")

                try:
                    master_recipe = json.loads(task_str) if task_str else {"actions": []}
                    max_retries = 2
                    attempt = 0
                    final_file_path = None
                    quality_score = 100.0

                    while attempt <= max_retries:
                        # Strip out human_review actions so the engine doesn't choke
                        safe_recipe = {"actions": [a for a in master_recipe.get("actions", []) if a.get("action") != "human_review"]}
                        # Human explicitly approved/steered this HITL recipe, so human_override=True
                        final_file_path, audit_log, failed_steps = engine.apply_recipe(raw_filepath, json.dumps(safe_recipe), human_override=True)

                        quality_score = 100.0
                        for entry in audit_log:
                            if entry.get("action") == "quality_validation":
                                quality_score = entry.get("details", {}).get("final_score", 100.0)

                        if failed_steps and attempt < max_retries:
                            print(f"[HITL Healer Agent] Errors detected. Triggering self-healing rewrite (Attempt {attempt+1})...")
                            if final_file_path and os.path.exists(final_file_path): os.remove(final_file_path)
                            raw_healed = swarm.run_healer_agent(filename, master_recipe, failed_steps)
                            healed_recipe = safe_parse_recipe(raw_healed)
                            if healed_recipe and isinstance(healed_recipe, dict):
                                if filename in healed_recipe and "actions" in healed_recipe[filename]:
                                    master_recipe["actions"] = healed_recipe[filename]["actions"]
                                elif "actions" in healed_recipe:
                                    master_recipe["actions"] = healed_recipe["actions"]
                            attempt += 1
                        elif quality_score < 90.0 and attempt < max_retries:
                            print(f"[HITL Controller] Quality Score {quality_score}/100 below threshold. Triggering repair loop (Attempt {attempt+1})...")
                            if final_file_path and os.path.exists(final_file_path): os.remove(final_file_path)
                            quality_feedback = [{"task": "Quality_Gate_Failure", "error": f"Current quality score is {quality_score}/100. Target is >=90. Please evaluate and add safe actions to resolve these specific issues."}]
                            raw_healed = swarm.run_healer_agent(filename, master_recipe, quality_feedback)
                            healed_recipe = safe_parse_recipe(raw_healed)
                            if healed_recipe and isinstance(healed_recipe, dict):
                                if filename in healed_recipe and "actions" in healed_recipe[filename]:
                                    master_recipe["actions"] = healed_recipe[filename]["actions"]
                                elif "actions" in healed_recipe:
                                    master_recipe["actions"] = healed_recipe["actions"]
                            attempt += 1
                        else:
                            # This is a human-approved recipe. We trust the output retention logic now.
                            break

                    if final_file_path:
                        if quality_score >= 90.0:
                            queue.update_file_status(filename, "COMPLETED")
                            print(f"[Background Worker] {filename} successfully marked as COMPLETED in DB.")
                            try: os.remove(raw_filepath)
                            except: pass
                        else:
                            queue.update_file_status(filename, "UNRESOLVED")
                            print(f"[Background Worker] {filename} marked as UNRESOLVED in DB due to score {quality_score}.")
                    else:
                        with queue._get_connection() as conn:
                            cur = conn.execute("SELECT status FROM task_queue WHERE filename=?", (filename,))
                            row = cur.fetchone()
                            if not row or row[0] != "PENDING_HUMAN_REVIEW":
                                queue.update_file_status(filename, "FAILED_RECIPE_ERROR")
                                print(f"[Background Worker] {filename} marked as FAILED in DB for Retry.")

                except Exception as e:
                    print(f"[Background Worker] Failed executing {filename}: {e}")
                    queue.update_file_status(filename, "FAILED_RECIPE_ERROR")

            time.sleep(3)
        except Exception as e:
            time.sleep(5)

# Start the background worker automatically when Flask starts
threading.Thread(target=process_hitl_queue, daemon=True).start()

def emit_thought(agent_name, thought_text):
    """Silently writes the Swarm's internal monologue to a live telemetry file."""
    thought_path = os.path.join(SYSTEM_WORKSPACE, "live_thoughts.json")
    try:
        log = []
        if os.path.exists(thought_path):
            with open(thought_path, 'r', encoding='utf-8') as f:
                log = json.load(f)

        log.append({"agent": agent_name, "thought": thought_text, "time": datetime.now().strftime("%H:%M:%S")})

        with open(thought_path, 'w', encoding='utf-8') as f:
            json.dump(log, f)
    except Exception as e:
        pass

@app.route('/api/live-thoughts', methods=['GET'])
def get_live_thoughts():
    """React polls this endpoint every 800ms to update the UI without freezing."""
    try:
        thought_path = os.path.join(SYSTEM_WORKSPACE, "live_thoughts.json")
        if os.path.exists(thought_path):
            with open(thought_path, 'r', encoding='utf-8') as f:
                return jsonify(json.load(f)), 200
        return jsonify([{"agent": "System", "thought": "Initializing Swarm Architecture..."}]), 200
    except:
        return jsonify([]), 200

# --- 2. LAYER 1: INTELLIGENT INGESTION (DUAL-LENS DIAGNOSTICS) ---
def extract_data_sample(filepath, filename):
    ext = filename.rsplit('.', 1)[1].lower()
    df = None

    try:
        if ext == 'csv': df = pd.read_csv(filepath)
        elif ext in ['xlsx', 'xls']: df = pd.read_excel(filepath, engine='openpyxl')
        elif ext == 'json':
            with open(filepath, 'r') as f:
                data = json.load(f)
            df = pd.json_normalize(data)
        elif ext == 'parquet': df = pd.read_parquet(filepath)
        elif ext == 'txt':
            try:
                df = pd.read_csv(filepath, sep='\t')
                if len(df.columns) == 1: df = pd.read_csv(filepath, sep=',')
            except:
                df = pd.read_csv(filepath, sep=',')
        elif ext == 'xml':
            df = pd.read_xml(filepath)
        elif ext in ['sqlite', 'db']:
            try:
                conn = sqlite3.connect(filepath)
                query = "SELECT name FROM sqlite_master WHERE type='table';"
                tables = pd.read_sql(query, conn)
                if not tables.empty:
                    first_table = tables['name'][0]
                    df = pd.read_sql(f"SELECT * FROM {first_table}", conn)
                conn.close()
            except Exception:
                df = pd.read_csv(filepath)
        elif ext == 'sql':
            with open(filepath, 'r', encoding='utf-8') as f:
                sql_script = f.read()
            sql_script = re.sub(r'ENGINE=InnoDB.*?;', ';', sql_script, flags=re.IGNORECASE)
            sql_script = re.sub(r'CHARACTER SET.*?;', ';', sql_script, flags=re.IGNORECASE)
            sql_script = re.sub(r'AUTO_INCREMENT', '', sql_script, flags=re.IGNORECASE)
            conn = sqlite3.connect(':memory:')
            try:
                conn.executescript(sql_script)
                query = "SELECT name FROM sqlite_master WHERE type='table';"
                tables = pd.read_sql(query, conn)
                if not tables.empty:
                    first_table = tables['name'][0]
                    df = pd.read_sql(f"SELECT * FROM {first_table}", conn)
            finally:
                conn.close()

        if df is None or df.empty:
            return None, 0

        df.columns = df.columns.astype(str).str.strip()
        total_rows = len(df)

        # B. VECTORIZED MATHEMATICAL MOLDS (Zero-Token Anomaly Detection)
        file_anomalies = []

        # 1. File-Level Structural Molds
        if df.isnull().all(axis=1).any(): file_anomalies.append("100_percent_empty_rows_detected")
        if df.astype(str).duplicated().any(): file_anomalies.append("duplicate_rows_detected")

        missing_cols = [col for col, count in df.isnull().sum().items() if 0 < count < total_rows]
        if len(missing_cols) >= 2 and total_rows > 0:
            for i in range(len(missing_cols)):
                for j in range(i+1, len(missing_cols)):
                    if (df[missing_cols[i]].notnull() & df[missing_cols[j]].notnull()).sum() == 0:
                        file_anomalies.append(f"schema_split_perfect_alternating_nulls: {missing_cols[i]} & {missing_cols[j]}")
                        break

        # 2. Column-Level Molds & Chaos Scoring
        column_profiles = []

        for col in df.columns:
            chaos_score = 0
            failed_molds = {}
            col_lower = str(col).lower()

            # A. Missingness Sieve
            null_count = int(df[col].isnull().sum())
            if null_count > 0:
                chaos_score += 1
                failed_molds["missing_values_count"] = null_count

            # B. Extreme Math, Negative Domain, & Float-Corrupted ID/ZIP/Phone Sieve
            if pd.api.types.is_numeric_dtype(df[col]):
                valid_num = df[col].dropna()
                if len(valid_num) > 0:
                    if valid_num.median() > 0 and (valid_num < 0).any():
                        chaos_score += 3
                        failed_molds["negative_domain_violations"] = valid_num[valid_num < 0].head(3).tolist()
                    if len(valid_num) > 3 and valid_num.std() > 0:
                        z_scores = np.abs((valid_num - valid_num.mean()) / valid_num.std())
                        outliers = valid_num[z_scores > 3.0].head(3).tolist()
                        if outliers:
                            chaos_score += 2
                            failed_molds["extreme_math_outliers"] = outliers
                    if any(k in col_lower for k in ['zip', 'postal', 'phone', 'contact', 'tel']):
                        chaos_score += 3
                        failed_molds["float_corrupted_identifier_or_zip"] = valid_num.head(3).tolist()

            # C. Text/Object Vectorized Sieves
            if pd.api.types.is_string_dtype(df[col]) or df[col].dtype == 'object':
                s_clean = df[col].dropna().astype(str)
                if not s_clean.empty:
                    s_stripped_ws = s_clean.str.strip()

                    # C0. Disguised Nulls Sieve ('Missing', 'TBD', 'Unknown', 'N/A')
                    disguised_mask = s_stripped_ws.str.lower().isin(['missing', 'tbd', 'unknown', 'n/a', 'na', 'none', 'null', 'pending', '-'])
                    if disguised_mask.any():
                        chaos_score += 3
                        failed_molds["disguised_null_tokens"] = s_stripped_ws[disguised_mask].unique()[:3].tolist()

                    # C1. The Coercion & Symbol-Trapped Numeric Sieve (Catches $193.77, $117,000, 23%, and single-cell text)
                    coerced_raw = pd.to_numeric(s_stripped_ws, errors='coerce')
                    raw_failures = s_stripped_ws[coerced_raw.isna()]

                    # Test stripping currency, percent, and comma symbols
                    symbol_mask = s_stripped_ws.str.contains(r'[$€£¥%]', regex=True, na=False)
                    s_symbol_stripped = s_stripped_ws.str.replace(r'[$€£¥%,\s]', '', regex=True)
                    coerced_stripped = pd.to_numeric(s_symbol_stripped, errors='coerce')
                    valid_stripped_ratio = coerced_stripped.notna().mean()

                    if symbol_mask.any() and valid_stripped_ratio > 0.50:
                        chaos_score += 4
                        failed_molds["symbol_trapped_numeric_or_currency"] = s_stripped_ws[symbol_mask].unique()[:3].tolist()
                        still_failing = s_stripped_ws[coerced_stripped.isna()]
                        if not still_failing.empty:
                            failed_molds["numeric_coercion_failures"] = still_failing.unique()[:3].tolist()
                    elif not raw_failures.empty and len(raw_failures) < len(s_stripped_ws):
                        chaos_score += 3
                        failed_molds["numeric_coercion_failures"] = raw_failures.unique()[:3].tolist()

                    # C1b. Unpadded ZIP / Float String Artifact Sieve ('8756' or '8756.0')
                    if any(k in col_lower for k in ['zip', 'postal', 'phone', 'contact']):
                        float_str_mask = s_stripped_ws.str.endswith('.0') | (
                            any(k in col_lower for k in ['zip', 'postal']) & s_stripped_ws.str.isdigit() & (s_stripped_ws.str.len() < 5)
                        )
                        if float_str_mask.any():
                            chaos_score += 3
                            failed_molds["unpadded_or_float_string_identifier"] = s_stripped_ws[float_str_mask].unique()[:3].tolist()

                    # C2. The Length Delta Sieve (Finds hidden whitespace)
                    delta_mask = s_clean.str.len() > s_stripped_ws.str.len()
                    if delta_mask.any():
                        chaos_score += 1
                        failed_molds["hidden_whitespace_detected"] = s_clean[delta_mask].unique()[:3].tolist()

                    # C3. The Unicode Sieve (Finds Mojibake / Corrupted Bytes)
                    ascii_mask = s_clean.map(lambda x: not str(x).isascii())
                    if ascii_mask.any():
                        chaos_score += 2
                        failed_molds["non_ascii_or_corrupted"] = s_clean[ascii_mask].unique()[:3].tolist()

                    # C4. The Bracket Boundary Sieve (Finds trapped JSON/Arrays safely)
                    bracket_mask = s_stripped_ws.str.match(r'^[\x7B\x5B\x3C].*[\x7D\x5D\x3E]$')
                    if bracket_mask.any():
                        chaos_score += 3
                        failed_molds["trapped_structural_objects"] = s_stripped_ws[bracket_mask].unique()[:3].tolist()

                    # C5. The Semantic Fragmentation & Casing Sieve (Fuzzy target)
                    if s_stripped_ws.nunique() > s_stripped_ws.str.lower().nunique():
                        chaos_score += 2
                        failed_molds["inconsistent_casing_variants"] = s_stripped_ws.value_counts().index[:5].tolist()
                    if 1 < s_stripped_ws.nunique() < 150 and (s_stripped_ws.nunique() / len(s_stripped_ws)) < 0.2:
                        chaos_score += 1
                        failed_molds["high_categorical_fragmentation"] = s_stripped_ws.value_counts().index[:5].tolist()

            if chaos_score > 0:
                column_profiles.append({
                    "col": str(col),
                    "type": str(df[col].dtype),
                    "score": chaos_score,
                    "molds": failed_molds
                })

        # 3. Token Diet Optimization: Sort by Chaos and Slice Top 15
        column_profiles.sort(key=lambda x: x["score"], reverse=True)
        top_chaotic = column_profiles[:15]

        # Keep a lightweight map of clean/omitted columns so agents can do joins and cross-column math
        chaotic_col_names = {p["col"] for p in top_chaotic}
        clean_columns = {str(col): str(df[col].dtype) for col in df.columns if str(col) not in chaotic_col_names}

        xray_payload = {
            "file_level_anomalies": file_anomalies,
            "chaotic_columns": {p["col"]: {"type": p["type"], "failed_molds": p["molds"]} for p in top_chaotic},
            "clean_columns": clean_columns
        }

        payload = json.dumps(xray_payload, default=str, separators=(',', ':'))
        return payload, total_rows

    except Exception as e:
        print(f"[Ingestion Error] Failed reading {filename}: {e}")
        return None, 0

# --- 3. THE REACT ENDPOINTS ---

@app.route('/api/workspace-files', methods=['GET'])
def get_workspace_files():
    files_list = []
    processed_bases = {}

    # 1. Check Processed Directory
    if os.path.exists(PROCESSED_DIR):
        for f in os.listdir(PROCESSED_DIR):
            if f.endswith('.bak'): continue

            if f.startswith('full_cleaned_'):
                orig_name = f.replace('full_cleaned_', '')
                base_name = orig_name.rsplit('.', 1)[0]
                status = "Sanitized"

                try:
                    queue = TaskQueue(db_path=os.path.join(SYSTEM_WORKSPACE, "task_queue.db"))
                    with queue._get_connection() as conn:
                        cur = conn.execute("SELECT status FROM task_queue WHERE filename=? OR filename LIKE ?", (orig_name, f"{base_name}%"))
                        row = cur.fetchone()
                        if row:
                            db_status = row[0]
                            if db_status == "UNRESOLVED": status = "Unresolved"
                            elif db_status in ["FAILED_RECIPE_ERROR", "FAILED_FATAL_ERROR", "FAILED_MAX_RETRIES"]: status = "Failed"
                            elif db_status in ["PENDING", "HITL_APPROVED", "BACKGROUND_PROCESSING"]: status = "Processing"
                            elif db_status == "PENDING_HUMAN_REVIEW": status = "Requires Review"
                            elif db_status in ["COMPLETED", "Sanitized"]: status = "Sanitized"
                except Exception:
                    pass

                files_list.append({"name": orig_name, "status": status})
                processed_bases[base_name] = status

            elif f.startswith('quarantined_records_'):
                files_list.append({"name": f, "status": "Quarantined"})

    # 2. Check Staging Directory
    if os.path.exists(UPLOAD_DIR):
        for f in os.listdir(UPLOAD_DIR):
            if allowed_file(f):
                base_name = f.rsplit('.', 1)[0]

                # If it's already in the UI list from step 1, skip adding it as Raw
                if base_name in processed_bases and processed_bases[base_name] in ["Sanitized", "Failed", "Processing", "Unresolved", "Requires Review"]:
                    continue

                status = "Raw"
                try:
                    queue = TaskQueue(db_path=os.path.join(SYSTEM_WORKSPACE, "task_queue.db"))
                    with queue._get_connection() as conn:
                        cur = conn.execute("SELECT status FROM task_queue WHERE filename=?", (f,))
                        row = cur.fetchone()
                        if row:
                            db_status = row[0]
                            if db_status == "UNRESOLVED": status = "Unresolved"
                            elif db_status in ["FAILED_RECIPE_ERROR", "FAILED_FATAL_ERROR", "FAILED_MAX_RETRIES"]: status = "Failed"
                            elif db_status in ["PENDING", "HITL_APPROVED", "BACKGROUND_PROCESSING"]: status = "Processing"
                            elif db_status == "PENDING_HUMAN_REVIEW": status = "Requires Review"
                except Exception:
                    pass

                if not any(existing['name'] == f for existing in files_list):
                    files_list.append({"name": f, "status": status})

    return jsonify({"files": files_list}), 200

@app.route('/api/upload', methods=['POST'])
def upload_file():
    if 'files' not in request.files:
        return jsonify({'error': 'No file part'}), 400

    files = request.files.getlist('files')
    saved_files = []
    splitter = MatrixSplitter(raw_dir=UPLOAD_DIR)

    # Ensure archive directory exists
    archive_dir = os.path.join(UPLOAD_DIR, 'archive')
    os.makedirs(archive_dir, exist_ok=True)

    for file in files:
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            filepath = os.path.join(UPLOAD_DIR, filename)
            file.save(filepath)

            ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''

            # --- SQLITE TABLE EXTRACTOR ---
            if ext in ['sqlite', 'db']:
                try:
                    conn = sqlite3.connect(filepath)
                    query = "SELECT name FROM sqlite_master WHERE type='table';"
                    tables = pd.read_sql_query(query, conn)['name'].tolist()
                    base_name = os.path.splitext(filename)[0]

                    for table in tables:
                        df = pd.read_sql_query(f"SELECT * FROM {table}", conn)
                        new_filename = f"{base_name}_{table}.csv"
                        new_filepath = os.path.join(UPLOAD_DIR, new_filename)
                        df.to_csv(new_filepath, index=False)
                        saved_files.append(new_filename)

                    conn.close()
                    # Move original to archive
                    shutil.move(filepath, os.path.join(archive_dir, filename))
                    print(f"[Staging Hub] Extracted {len(tables)} distinct table(s) from {filename}.")
                    continue
                except Exception as e:
                    print(f"[SQLite Extractor] Failed to extract tables: {e}")

            # --- MULTI-SHEET EXCEL EXTRACTOR ---
            elif ext in ['xlsx', 'xls']:
                try:
                    with pd.ExcelFile(filepath, engine='openpyxl' if ext == 'xlsx' else None) as xls:
                        sheet_names = xls.sheet_names
                        base_name = os.path.splitext(filename)[0]

                        if len(sheet_names) > 1:
                            for sheet in sheet_names:
                                df = pd.read_excel(xls, sheet_name=sheet)
                                new_filename = f"{base_name}_{sheet}.csv"
                                new_filepath = os.path.join(UPLOAD_DIR, new_filename)
                                df.to_csv(new_filepath, index=False)
                                # Let the Matrix Splitter double-check the new sheet for stacked tables
                                extracted_filenames = splitter.split_stacked_report(new_filepath, new_filename)
                                saved_files.extend(extracted_filenames)

                    # Now that the 'with' block is over, the file is unlocked and can be moved safely
                    if len(sheet_names) > 1:
                        shutil.move(filepath, os.path.join(archive_dir, filename))
                        print(f"[Staging Hub] Extracted {len(sheet_names)} distinct sheets from {filename}.")
                        continue
                except Exception as e:
                    print(f"[Excel Extractor] Failed to extract sheets: {e}")

            # --- STANDARD MATRIX SPLITTER (For single-sheet CSVs/Excel) ---
            extracted_filenames = splitter.split_stacked_report(filepath, filename)
            saved_files.extend(extracted_filenames)
            print(f"[Staging Hub] Ingested {len(extracted_filenames)} file(s) from {filename}.")

    if saved_files:
        return jsonify({'files': saved_files, 'message': 'Upload staged successfully. Ready for Swarm.'}), 200
    else:
        return jsonify({'error': 'Failed to process files. Unsupported format.'}), 500

@app.route('/api/connect-db', methods=['POST'])
def connect_db():
    """Enterprise ETL Connector: Pulls tables directly from live SQL servers."""
    data = request.json or {}
    db_type = data.get('type')
    host = data.get('host')
    port = data.get('port')
    user = data.get('user')
    password = data.get('password')
    dbname = data.get('dbname')

    if not all([db_type, host, port, user, dbname]):
        return jsonify({"error": "Missing required database credentials."}), 400

    try:
        # 1. Build the Secure Connection String
        if db_type == 'postgresql':
            conn_str = f"postgresql://{user}:{password}@{host}:{port}/{dbname}"
        elif db_type == 'mysql':
            conn_str = f"mysql+pymysql://{user}:{password}@{host}:{port}/{dbname}"
        else:
            return jsonify({"error": "Unsupported database engine. Use postgresql or mysql."}), 400

        # 2. Connect to the Live Server
        from sqlalchemy import create_engine, inspect
        engine = create_engine(conn_str)
        inspector = inspect(engine)
        tables = inspector.get_table_names()

        if not tables:
            return jsonify({"error": f"Connected successfully, but database '{dbname}' contains no tables."}), 404

        # 3. Extract Tables to Staging Area
        saved_files = []
        for table in tables:
            print(f"[ETL Connector] Downloading table: {table}...")
            df = pd.read_sql_table(table, con=engine)

            # Save as standard CSV for the Swarm to process
            filename = f"{dbname}_{table}.csv"
            filepath = os.path.join(UPLOAD_DIR, filename)
            df.to_csv(filepath, index=False)
            saved_files.append(filename)

        print(f"[ETL Connector] Extracted {len(saved_files)} tables from {db_type.upper()} server.")
        return jsonify({
            "message": "Database extracted successfully.",
            "files": saved_files
        }), 200

    except Exception as e:
        error_msg = str(e)
        print(f"[ETL Connector] Connection Failed: {error_msg}")
        return jsonify({"error": error_msg}), 500

@app.route('/api/clean', methods=['POST'])
def clean_data():
    try:
        req_data = request.get_json(silent=True) or {}
        domain_context = req_data.get('context', '').strip()

        files_to_clean = [f for f in os.listdir(UPLOAD_DIR) if allowed_file(f)]
        if not files_to_clean:
            return jsonify({"error": "No files found in staging area. Please upload first."}), 400

        print(f"\n[Phase 1 & 2: Batching & Memory] Initiating processing for {len(files_to_clean)} files...")
        if domain_context:
            print(f"[Context Engine] Active Domain Knowledge injected: '{domain_context}'")

        global_blackboard = {}
        xray_collection = None
        recipe_cache_collection = None

        if HAS_CHROMADB:
            try:
                chroma_client = chromadb.PersistentClient(path=os.path.join(SYSTEM_WORKSPACE, "chroma_db"))
                xray_collection = chroma_client.get_or_create_collection(name="workspace_scout")
                recipe_cache_collection = chroma_client.get_or_create_collection(name="semantic_recipe_cache")
            except Exception as e:
                print(f" Vector DB failed to initialize: {e}")

        files_to_swarm = []
        cached_recipes = {}

        for filename in files_to_clean:
            filepath = os.path.join(UPLOAD_DIR, filename)
            current_data_str, _ = extract_data_sample(filepath, filename)

            if current_data_str:
                if domain_context:
                    try:
                        p = json.loads(current_data_str)
                        p["xray_metadata"]["domain_context"] = domain_context
                        current_data_str = json.dumps(p, default=str, separators=(',', ':'))
                    except Exception: pass

                global_blackboard[filename] = current_data_str

                cache_hit = False
                if recipe_cache_collection:
                    try:
                        results = recipe_cache_collection.query(
                            query_texts=[current_data_str],
                            n_results=1
                        )
                        if results['distances'] and len(results['distances'][0]) > 0:
                            distance = results['distances'][0][0]
                            if distance < 0.1:
                                cached_recipe_str = results['metadatas'][0][0]['recipe']
                                cached_recipes[filename] = json.loads(cached_recipe_str)
                                cache_hit = True
                                print(f"[Semantic Bypass] Cache hit for {filename}! (Distance: {distance:.3f}) Bypassing Cloud APIs.")
                    except Exception:
                        pass

                if not cache_hit:
                    files_to_swarm.append(filename)

                if xray_collection:
                    try:
                        xray_collection.upsert(
                            documents=[current_data_str],
                            metadatas=[{"filename": filename}],
                            ids=[filename]
                        )
                    except Exception:
                        pass

        global_plan = {}
        task_groups = {
            "structural": {}, "casting": {}, "formatting": {},
            "imputation": {}, "anomaly": {}, "fuzzy": {}, "geospatial": {}
        }

        supervisor_payload = {}

        def chunk_dict(data_dict, chunk_size=3):
            keys = list(data_dict.keys())
            for i in range(0, len(keys), chunk_size):
                yield {k: data_dict[k] for k in keys[i:i + chunk_size]}

        if files_to_swarm:
            print(f"\n[Task-Grouped Batching] Executing Global Supervisor Pass for {len(files_to_swarm)} uncached files...")
            for fname in files_to_swarm:
                try:
                    parsed = json.loads(global_blackboard[fname])
                    supervisor_payload[fname] = parsed.get("xray_metadata", parsed)
                except: pass

            supervisor_chunks = list(chunk_dict(supervisor_payload, chunk_size=3))
            for i, chunk in enumerate(supervisor_chunks):
                if len(supervisor_chunks) > 1:
                    print(f"   -> Processing Supervisor Batch {i+1}/{len(supervisor_chunks)}...")

                chunk_plan = swarm.run_supervisor_agent(json.dumps(chunk, default=str, separators=(',', ':')))
                if isinstance(chunk_plan, dict):
                    global_plan.update(chunk_plan)

            print(f"[Global Supervisor Plan Map]: {json.dumps(global_plan, indent=2)}")

            for fname, tasks in global_plan.items():
                if fname not in global_blackboard:
                    continue

                if isinstance(tasks, list):
                    for task in tasks:
                        if task in task_groups:
                            task_groups[task][fname] = global_blackboard[fname]

        global_recipes = {fname: {"actions": []} for fname in files_to_clean}
        for fname, recipe in cached_recipes.items():
            global_recipes[fname] = recipe

        file_confidences = {fname: 1.0 for fname in files_to_clean}

        def merge_batch_recipes(agent_name, batch_result_str, chunk_filenames):
            try:
                if not batch_result_str: return

                json_match = re.search(r'\{[\s\S]*\}', batch_result_str)
                clean_str = json_match.group(0) if json_match else batch_result_str.replace("```json", "").replace("```", "").strip()

                try:
                    parsed = json.loads(clean_str)
                except json.JSONDecodeError:
                    clean_str = clean_str[:clean_str.rfind('}')+1]
                    parsed = json.loads(clean_str)

                for fname, recipe in parsed.items():
                    if fname in global_recipes and "actions" in recipe:
                        global_recipes[fname]["actions"].extend(recipe["actions"])
                        conf = recipe.get("confidence", 1.0)
                        if conf < file_confidences[fname]:
                            file_confidences[fname] = conf

                        if conf < 0.85 and recipe.get("hitl_question"):
                            target_col = recipe["actions"][0].get("col", "Dataset") if recipe["actions"] else "Dataset"
                            global_recipes[fname]["actions"].append({
                                "action": "human_review",
                                "col": target_col,
                                "hitl_question": f"[{agent_name} Agent] {recipe['hitl_question']}",
                                "options": recipe.get("options", [])
                            })

                print(f" [{agent_name} Agent] Successfully applied aggregated batch logic.")
            except Exception as e:
                print(f"[Batch Parsing Error] Failed to parse {agent_name} output: {e}")
                for fname in chunk_filenames:
                    if fname in global_recipes:
                        file_confidences[fname] = 0.50 # Force HITL Route
                        global_recipes[fname]["actions"].append({
                            "action": "human_review",
                            "col": "Dataset",
                            "hitl_question": f"[{agent_name} Agent] Critical AI Error: The model hallucinated malformed JSON ({e}). I bypassed this step to prevent data corruption. Please review manually.",
                            "options": []
                        })

        if files_to_swarm:
            print("\n[Task-Grouped Batching] Triggering Aggregated Micro-Agents (Batched)...")

            def execute_batched_agent(agent_name, agent_func, data_dict):
                if not data_dict: return
                chunks = list(chunk_dict(data_dict, chunk_size=2))
                for i, chunk in enumerate(chunks):
                    if len(chunks) > 1:
                        print(f"   -> {agent_name} Batch {i+1}/{len(chunks)}...")

                    chunk_filenames = list(chunk.keys())
                    merge_batch_recipes(agent_name, agent_func(json.dumps(chunk, default=str, separators=(',', ':'))), chunk_filenames)

            execute_batched_agent("Structural", swarm.run_structural_agent, task_groups["structural"])
            execute_batched_agent("Casting", swarm.run_casting_agent, task_groups["casting"])
            execute_batched_agent("Formatting", swarm.run_formatting_agent, task_groups["formatting"])
            execute_batched_agent("Imputation", swarm.run_imputation_agent, task_groups["imputation"])
            execute_batched_agent("Anomaly", swarm.run_anomaly_agent, task_groups["anomaly"])
            execute_batched_agent("Fuzzy", swarm.run_fuzzy_agent, task_groups["fuzzy"])
            execute_batched_agent("Geospatial", swarm.run_geospatial_agent, task_groups["geospatial"])
            files_for_critic = {
                fname: {
                    "xray_metadata": supervisor_payload.get(fname, {}),
                    "proposed_recipe": global_recipes[fname]
                }
                for fname in files_to_swarm if file_confidences.get(fname, 1.0) < 0.85 and len(global_recipes[fname]["actions"]) > 0
            }

            if files_for_critic:
                print(f"\n[Critic Agent] Auditing {len(files_for_critic)} low-confidence recipe(s) for statistical safety...")
                critic_chunks = list(chunk_dict(files_for_critic, chunk_size=3))
                for i, chunk in enumerate(critic_chunks):
                    if len(critic_chunks) > 1:
                        print(f"   -> Critic Batch {i+1}/{len(critic_chunks)}...")

                    critic_res = swarm.run_critic_agent(json.dumps(chunk, default=str, separators=(',', ':')))
                    try:
                        json_match = re.search(r'\{[\s\S]*\}', critic_res)
                        c_clean = json_match.group(0) if json_match else critic_res.replace("```json", "").replace("```", "").strip()
                        try:
                            c_parsed = json.loads(c_clean)
                        except json.JSONDecodeError:
                            c_clean = c_clean[:c_clean.rfind('}')+1]
                            c_parsed = json.loads(c_clean)

                        for fname, c_recipe in c_parsed.items():
                            if fname in global_recipes:
                                # Preserve existing human_review questions from micro-agents
                                existing_reviews = [a for a in global_recipes[fname]["actions"] if a.get("action") == "human_review"]
                                if "actions" in c_recipe:
                                    global_recipes[fname]["actions"] = c_recipe["actions"] + existing_reviews
                                # Never allow Critic to artificially raise confidence above 0.80 if a micro-agent already requested HITL review
                                critic_conf = c_recipe.get("confidence", file_confidences.get(fname, 1.0))
                                file_confidences[fname] = min(file_confidences.get(fname, 1.0), critic_conf)

                                if c_recipe.get("confidence", 1.0) < 0.85 and c_recipe.get("hitl_question"):
                                    target_col = c_recipe["actions"][0].get("col", "Dataset") if c_recipe["actions"] else "Dataset"
                                    global_recipes[fname]["actions"].append({
                                        "action": "human_review",
                                        "col": target_col,
                                        "hitl_question": f"[Critic Agent] {c_recipe['hitl_question']}",
                                        "options": c_recipe.get("options", [])
                                    })
                    except Exception as e:
                        print(f"[Critic Agent] Failed to parse audited batch: {e}")
                        for fname in chunk.keys():
                            if fname in global_recipes:
                                file_confidences[fname] = 0.50 # Force HITL
                                global_recipes[fname]["actions"].append({
                                    "action": "human_review",
                                    "col": "Dataset",
                                    "hitl_question": f"[Critic Agent] Safety audit failed due to malformed AI output ({e}). I cannot guarantee the safety of these transformations. Please review manually.",
                                    "options": []
                                })

        # --- PRE-EXECUTION GUARDIAN SCAN & BATCHED INTERN REPORTING ---
        global_intern_reports = {}
        batched_intern_payload = {}
        guardian_findings = {}

        print("\n[Pre-Execution Scan] Running Semantic Guardian across all files...")
        for filename in files_to_clean:
            current_data = global_blackboard.get(filename)
            if not current_data: continue

            try:
                parsed_data = json.loads(current_data)
                sample_records = parsed_data.get("curated_sample", [])
                xray_meta = parsed_data.get("xray_metadata", {})
                total_r = xray_meta.get("total_rows", 0)
                missing_counts = xray_meta.get("missing_values", {})
                dtypes = xray_meta.get("dtypes", {})

                hitl_triggered = False
                column_profiles = {}

                # 1. Universal Structural Dirt: Missingness Profile per Column
                for col, count in missing_counts.items():
                    if total_r > 0:
                        pct = (count / total_r) * 100
                        if col not in column_profiles: column_profiles[col] = []
                        column_profiles[col].append(f"Missing {count} values ({pct:.1f}% of total rows).")
                        if pct > 25: hitl_triggered = True

                # 2. Universal Schema Splits (Correlational Math findings from X-Ray)
                schema_splits = xray_meta.get("schema_splits", [])
                for split in schema_splits:
                    # e.g., split = "Contact and Contact_Numbers"
                    cols_in_split = [c.strip() for c in split.split("and")]
                    joint_key = " & ".join(cols_in_split)
                    if joint_key not in column_profiles: column_profiles[joint_key] = []
                    column_profiles[joint_key].append(f"Relational Issue: Perfect alternating missingness indicating a split schema.")
                    hitl_triggered = True

                # 3. Universal Semantic, Formatting & Encoding Dirt (Dynamic Check)
                if sample_records:
                    df_sample = pd.DataFrame(sample_records)
                    for col in df_sample.columns:
                        if col not in column_profiles: column_profiles[col] = []

                        for val in df_sample[col].dropna():
                            val_str = str(val).strip()

                            # A. Dynamic Agentic Tripwire for Unresolvable Encoding & Mojibake
                            if '' in val_str or 'CORRUPTED_BINARY_BLOB' in val_str or any(unicodedata.category(c).startswith('C') for c in val_str if c not in ('\n', '\r', '\t')):
                                column_profiles[col].append(f"Encoding Dirt: Contains unresolvable character corruption, Mojibake, or hidden control bytes.")
                                hitl_triggered = True

                            # B. Structural Dirt: Nested arrays/lists
                            elif val_str.startswith('[') and val_str.endswith(']'):
                                column_profiles[col].append(f"Structural Dirt: Contains trapped nested arrays/lists.")
                                hitl_triggered = True

                            # C. Formatting Dirt: Whitespace
                            elif re.search(r'^\s+|\s+$', val_str):
                                column_profiles[col].append(f"Formatting Dirt: Contains leading/trailing whitespace.")
                                hitl_triggered = True

                if hitl_triggered:
                    groups = []

                    for key, issues in column_profiles.items():
                        if not issues: continue

                        current_cols = set(c.strip() for c in key.split('&'))
                        matched_indices = []

                        # Find ALL existing groups that share a column with the current issue
                        for i, (g_cols, g_issues) in enumerate(groups):
                            if current_cols.intersection(g_cols):
                                matched_indices.append(i)

                        if not matched_indices:
                            # No overlap found, create a new group
                            groups.append((current_cols, list(set(issues))))
                        else:
                            # Overlap found! Merge the current issue into the first matched group
                            base_idx = matched_indices[0]
                            groups[base_idx][0].update(current_cols)
                            groups[base_idx][1].extend(issues)

                            # If it matched MULTIPLE groups (e.g., bridging 'Contact' and 'Contact_Numbers'),
                            # absorb all of them into the master group and delete the duplicates.
                            for idx in reversed(matched_indices[1:]):
                                groups[base_idx][0].update(groups[idx][0])
                                groups[base_idx][1].extend(groups[idx][1])
                                del groups[idx]

                    # Reconstruct the final dictionary for the Intern AI
                    merged_profiles = {}
                    for g_cols, g_issues in groups:
                        new_key = " & ".join(sorted(g_cols))
                        merged_profiles[new_key] = list(set(g_issues))

                    guardian_findings[filename] = {
                        "profiles": merged_profiles,
                        "hitl_triggered": True
                    }

                    batched_intern_payload[filename] = {
                        "column_profiles": merged_profiles,
                        "sample_data": sample_records[:5],
                        "instruction": "For each key in the column_profiles dictionary, write exactly ONE comprehensive HITL question that addresses ALL listed problems for those columns. Provide up to 4 actionable options."
                    }

            except Exception as e:
                print(f"[Semantic Guardian] Pre-scan failed for {filename}: {e}")

        # Execute ONE batched API call for the Intern Agent
        if batched_intern_payload:
            print(f"\n[Intern Agent] Executing ONE batched report for {len(batched_intern_payload)} file(s) to save API calls...")
            try:
                intern_chunks = list(chunk_dict(batched_intern_payload, chunk_size=3))
                for chunk in intern_chunks:
                    raw_intern_res = swarm.generate_batched_intern_report(chunk)
                    clean_res = raw_intern_res.replace("```json", "").replace("```", "").strip()
                    json_match = re.search(r'\{[\s\S]*\}', clean_res)
                    if json_match: clean_res = json_match.group(0)
                    parsed_res = json.loads(clean_res)
                    if isinstance(parsed_res, dict):
                        global_intern_reports.update(parsed_res)
            except Exception as e:
                print(f"[Intern Agent] Batched summary failed: {e}")

        # 2. Initialize Task Queue for Local Execution
        queue = TaskQueue(db_path=os.path.join(SYSTEM_WORKSPACE, "task_queue.db"))

        with queue._get_connection() as conn:
            for filename in files_to_clean:
                conn.execute("DELETE FROM task_queue WHERE filename=?", (filename,))
            conn.commit()

        for filename in files_to_clean:
            queue.add_file_to_queue(filename, ["Apply_Batch_Recipe"])

        engine = DeterministicEngine(output_dir=PROCESSED_DIR, workspace_dir=UPLOAD_DIR, audit_dir=AUDIT_DIR, swarm=swarm)
        batch_results = []

        # 3. The Self-Healing Event Loop
        active_processing = True
        while active_processing:
            current_job = queue.get_next_pending_file()

            if not current_job:
                active_processing = False
                break

            filename = current_job["filename"]
            raw_filepath = os.path.join(UPLOAD_DIR, filename)

            if not os.path.exists(raw_filepath):
                queue.update_file_status(filename, "FAILED_FILE_MISSING")
                continue

            if current_job["retry_count"] > 3:
                print(f"[Task Queue] Max retries exceeded for {filename}. Marking as FAILED.")
                queue.update_file_status(filename, "FAILED_MAX_RETRIES")
                continue

            print(f"\n --- Local Execution Engine: {filename} (Attempt {current_job['retry_count'] + 1}) ---")

            try:
                current_data = global_blackboard.get(filename)
                if not current_data:
                    queue.update_file_status(filename, "FAILED_NO_DATA")
                    continue

                master_recipe = global_recipes.get(filename, {"actions": []})
                file_plan = global_plan.get(filename, [])

                findings = guardian_findings.get(filename)
                hitl_triggered = findings["hitl_triggered"] if findings else False

                if hitl_triggered:
                    file_confidences[filename] = 0.50 # Force Route to HITL UI

                    # Apply the COLUMN/GROUP-SPECIFIC Intern Reports cleanly
                    file_reports = global_intern_reports.get(filename, {})

                    # Clear out raw symptom actions and replace with the AI's comprehensive multi-part reports
                    master_recipe["actions"] = [a for a in master_recipe["actions"] if a.get("action") not in ["flag_missing", "human_review", "quarantine_invalid_id"]]

                    for group_key, report in file_reports.items():
                        primary_col = group_key.split('&')[0].strip()
                        master_recipe["actions"].append({
                            "action": "human_review",
                            "col": primary_col,
                            "hitl_question": report.get("hitl_question", f"Comprehensive review required for {group_key}."),
                            "options": report.get("options", [])
                        })

                final_conf = file_confidences.get(filename, 1.0)
                if final_conf < 0.85:
                    print(f"⏸ [HITL Router] {filename} confidence ({final_conf}) too low. Routing to Human Review.")
                    queue.update_file_status(filename, "PENDING_HUMAN_REVIEW", pending_tasks=[master_recipe])
                    batch_results.append({
                        "file": filename,
                        "status": "Requires Review",
                        "retries": current_job["retry_count"],
                        "path": "Routed to HITL UI"
                    })
                    continue

                def append_recipe(recipe_str):
                    try:
                        if recipe_str:
                            clean_str = recipe_str.replace("```json", "").replace("```", "").strip()
                            try:
                                parsed = json.loads(clean_str)
                            except json.JSONDecodeError:
                                clean_str = clean_str[:clean_str.rfind('}')+1]
                                parsed = json.loads(clean_str)

                            if isinstance(parsed, dict) and "actions" in parsed:
                                master_recipe["actions"].extend(parsed["actions"])
                    except: pass

                if "join" in file_plan and len(files_to_clean) > 1 and filename in files_to_swarm:
                    scout_payload = {}
                    if xray_collection:
                        print(f"[Vector Scout] Querying semantic neighbors for {filename}...")
                        results = xray_collection.query(
                            query_texts=[current_data],
                            n_results=min(2, len(files_to_clean) - 1)
                        )
                        matched_files = []
                        for meta_list in results["metadatas"]:
                            for meta in meta_list:
                                if meta["filename"] != filename:
                                    matched_files.append(meta["filename"])
                        for m_file in matched_files:
                            scout_payload[m_file] = global_blackboard.get(m_file)
                    else:
                        scout_payload = {k: v for k, v in global_blackboard.items() if k != filename}

                    append_recipe(swarm.run_join_agent(current_data, json.dumps(scout_payload, default=str, separators=(',', ':'))))

                max_retries = 2
                attempt = 0
                final_file_path = None

                while attempt <= max_retries:
                    # Remove human_review tags before sending to the strict Deterministic Engine
                    safe_recipe = {"actions": [a for a in master_recipe["actions"] if a.get("action") != "human_review"]}
                    final_file_path, audit_log, failed_steps = engine.apply_recipe(raw_filepath, json.dumps(safe_recipe))

                    quality_score = 100.0
                    for entry in audit_log:
                        if entry.get("action") == "quality_validation":
                            quality_score = entry.get("details", {}).get("final_score", 100.0)

                    if failed_steps and attempt < max_retries:
                        print(f"[Healer Agent] Errors detected. Triggering self-healing rewrite (Attempt {attempt+1})...")
                        raw_healed = swarm.run_healer_agent(filename, master_recipe, failed_steps)
                        healed_recipe = safe_parse_recipe(raw_healed)
                        if healed_recipe and isinstance(healed_recipe, dict):
                            if filename in healed_recipe and "actions" in healed_recipe[filename]:
                                master_recipe["actions"] = healed_recipe[filename]["actions"]
                            elif "actions" in healed_recipe:
                                master_recipe["actions"] = healed_recipe["actions"]
                        attempt += 1
                    elif quality_score < 90.0 and attempt < max_retries:
                        print(f"[Iterative Controller] Quality Score {quality_score}/100 below threshold. Triggering repair loop (Attempt {attempt+1})...")
                        if final_file_path and os.path.exists(final_file_path): os.remove(final_file_path)

                        # Gather actual residual dirt to stop silent bypasses
                        residual_details = ""
                        try:
                            df_current = pd.read_csv(final_file_path) if final_file_path and final_file_path.endswith('.csv') else pd.DataFrame()
                            if not df_current.empty:
                                leftovers = []
                                nulls = df_current.isnull().sum()
                                for c, count in nulls.items():
                                    if count > 0: leftovers.append(f"[Structural] '{c}' lacks {count} values")

                                num_cols = df_current.select_dtypes(include='number').columns
                                for c in num_cols:
                                    if (df_current[c] < 0).sum() > 0 and df_current[c].median() > 0:
                                        leftovers.append(f"[Semantic] '{c}' has negative values in positive domain")

                                text_cols = df_current.select_dtypes(include=['object', 'string']).columns
                                for c in text_cols:
                                    if df_current[c].astype(str).str.contains(r'^\s+|\s+$', regex=True).any():
                                        leftovers.append(f"[Semantic] Formatting: '{c}' contains hidden whitespaces")

                                if leftovers:
                                    residual_details = " Specific residual issues detected: " + ", ".join(leftovers) + "."
                        except: pass

                        quality_feedback = [{"task": "Quality_Gate_Failure", "error": f"Current quality score is {quality_score}/100. Target is >=90.{residual_details} Please evaluate and add safe actions to resolve these specific issues."}]
                        raw_healed = swarm.run_healer_agent(filename, master_recipe, quality_feedback)
                        healed_recipe = safe_parse_recipe(raw_healed)
                        if healed_recipe and isinstance(healed_recipe, dict):
                            if filename in healed_recipe and "actions" in healed_recipe[filename]:
                                master_recipe["actions"] = healed_recipe[filename]["actions"]
                            elif "actions" in healed_recipe:
                                master_recipe["actions"] = healed_recipe["actions"]
                        attempt += 1
                    else:
                        if failed_steps:
                            print(f"[System Alert] Unhealable actions detected in {filename}. Injecting to UI.")
                            for err in failed_steps:
                                audit_log.append({
                                    "action": "quality_validation_warning",
                                    "status": "Failed",
                                    "details": f"[Execution Failure] The AI tried to run an action but failed: {err.get('error', 'Unknown Error')}"
                                })
                        missing_before = 0
                        missing_after = 0
                        dupes_after = 0
                        retention = 100.0

                        for entry in audit_log:
                            if entry.get("action") == "quality_validation":
                                metrics = entry.get("details", {}).get("metrics", {})
                                missing_before = metrics.get("missing_values_before", 0)
                                missing_after = metrics.get("missing_values_after", 0)
                                dupes_after = metrics.get("duplicate_rows_after", 0)
                                retention = metrics.get("rows_retained_percentage", 100.0)

                        # Detect ONLY unauthorized structural damage (new nulls)
                        damage_reasons = []
                        if missing_after > missing_before:
                            damage_reasons.append(f"{missing_after - missing_before} new unparseable/missing values created")
                        if dupes_after > 0:
                            damage_reasons.append(f"{dupes_after} duplicate rows created")
                        if retention < 95.0:
                            damage_reasons.append(f"excessive data loss (only {retention:.1f}% rows retained)")

                        if damage_reasons:
                            damage_str = " and ".join(damage_reasons)
                            print(f"⏸ [Post-Execution HITL] Collateral damage detected: {damage_str}. Routing to Human Review.")
                            master_recipe["actions"].append({
                                "action": "human_review",
                                "col": "Dataset",
                                "hitl_question": f"[Post-Execution Guardian] I successfully standardized the file, but encountered collateral damage: {damage_str}. I am not authorized to destructively drop or quarantine this data without your explicit permission. How should I proceed?",
                                "options": [
                                    "Quarantine the affected rows safely",
                                    "Drop the affected rows completely"
                                ]
                            })
                            queue.update_file_status(filename, "PENDING_HUMAN_REVIEW", pending_tasks=[master_recipe])

                            # Delete the dry-run file so it doesn't show up in processed_ready yet
                            if final_file_path and os.path.exists(final_file_path):
                                os.remove(final_file_path)

                            # Delete the dry-run audit directory
                            clean_base = os.path.splitext(filename)[0].replace("full_cleaned_", "")
                            unified_dir = os.path.join(AUDIT_DIR, clean_base)
                            if os.path.exists(unified_dir):
                                import shutil
                                shutil.rmtree(unified_dir, ignore_errors=True)

                            final_file_path = None # Prevents the raw file from being deleted below
                            break

                        elif quality_score >= 90.0:
                            print(f"[Quality Gate] Passed! Final Score: {quality_score}/100")
                            queue.update_file_status(filename, "COMPLETED")
                        else:
                            print(f"[Quality Gate] Max repair loops reached. Halting with Score: {quality_score}/100")
                            queue.update_file_status(filename, "UNRESOLVED")
                        break

                if final_file_path:
                    # Safely determine the final status for the frontend response
                    with queue._get_connection() as conn:
                        cur = conn.execute("SELECT status FROM task_queue WHERE filename=?", (filename,))
                        row = cur.fetchone()
                        actual_status = row[0] if row else ""

                    if actual_status == "PENDING_HUMAN_REVIEW":
                        final_status = "Requires Review"
                    else:
                        final_status = "Sanitized" if quality_score >= 90.0 else "Unresolved"

                    batch_results.append({
                        "file": filename,
                        "status": final_status,
                        "quality_score": quality_score,
                        "retries": current_job["retry_count"],
                        "path": final_file_path
                    })

                    if filename in files_to_swarm and recipe_cache_collection and quality_score >= 90.0:
                        try:
                            recipe_cache_collection.add(
                                documents=[current_data],
                                metadatas=[{"filename": filename, "recipe": json.dumps(master_recipe)}],
                                ids=[f"cache_{filename}_{int(time.time())}"]
                            )
                            print(f"[Semantic Memory] Cached recipe for future identical files: {filename}")
                        except Exception: pass

                    # Only delete the raw file if it reached 90+ score and is NOT pending human review
                    if quality_score >= 90.0 and actual_status != "PENDING_HUMAN_REVIEW":
                        try:
                            os.remove(raw_filepath)
                        except Exception:
                            pass
                else:
                    conn = queue._get_connection()
                    try:
                        cur = conn.execute("SELECT status FROM task_queue WHERE filename=?", (filename,))
                        row = cur.fetchone()
                        if not row or row[0] != "PENDING_HUMAN_REVIEW":
                            queue.update_file_status(filename, "FAILED_RECIPE_ERROR")
                            batch_results.append({"file": filename, "status": "Failed", "retries": current_job["retry_count"]})
                        else:
                            # Safely route the UI to the Safety Gate!
                            batch_results.append({"file": filename, "status": "Requires Review", "retries": current_job["retry_count"]})
                    finally:
                        conn.close()

            except Exception as e:
                error_msg = str(e)
                print(f"[Queue Execution Error] {filename}: {error_msg}")

                with queue._get_connection() as conn:
                    cur = conn.execute("SELECT status FROM task_queue WHERE filename=?", (filename,))
                    row = cur.fetchone()

                if row and row[0] == "PENDING_HUMAN_REVIEW":
                    print(f"[Task Queue] Preserved HITL status for {filename} despite API crash.")
                    continue # Skip the failure update and leave it in HITL

                if "429" in error_msg or "timeout" in error_msg.lower():
                    queue.update_file_status(filename, "RATE_LIMITED", increment_retry=True)
                    time.sleep(2)
                else:
                    queue.update_file_status(filename, "FAILED_FATAL_ERROR")
        return jsonify({
            "message": f"Successfully processed {len(batch_results)} files using Task-Grouped Batching & Semantic Memory.",
            "results": batch_results
        }), 200
    except Exception as e:
        print(f"\n[Supervisor Crash]: {str(e)}")
        return jsonify({"error": str(e)}), 500

# --- UPGRADE A ENDPOINTS FOR BUILT-IN UI EDITOR & BYPASS ---

@app.route('/api/preview', methods=['GET', 'POST'])
def preview_dataset():
    """Server-Side Paginated Data Preview Endpoint for Built-In UI Editor."""
    data = request.args if request.method == 'GET' else (request.json or {})
    filename = data.get('file')
    page = int(data.get('page', 1))
    page_size = int(data.get('page_size', 50))
    search_query = data.get('search', '').strip()

    if search_query.lower() == 'undefined':
        search_query = ''

    if not filename:
        return jsonify({"error": "Missing file parameter"}), 400

    safe_base = os.path.splitext(filename)[0]
    staged_path = os.path.join(UPLOAD_DIR, filename)

    # Check original extension, then fallback to CSV/SQLite conversions
    processed_path = os.path.join(PROCESSED_DIR, f"full_cleaned_{filename}")
    processed_csv = os.path.join(PROCESSED_DIR, f"full_cleaned_{safe_base}.csv")
    processed_db = os.path.join(PROCESSED_DIR, f"full_cleaned_{safe_base}.sqlite")

    target_path = None

    if filename.startswith("quarantined_records_"):
        q_path = os.path.join(PROCESSED_DIR, filename)
        if os.path.exists(q_path): target_path = q_path
    elif os.path.exists(processed_path): target_path = processed_path
    elif os.path.exists(processed_csv): target_path = processed_csv
    elif os.path.exists(processed_db): target_path = processed_db
    elif os.path.exists(staged_path): target_path = staged_path

    if not target_path or not os.path.exists(target_path):
        return jsonify({"error": f"File {filename} not found in workspace"}), 404

    try:
        ext = target_path.rsplit('.', 1)[1].lower() if '.' in target_path else ''
        if ext == 'csv': df = pd.read_csv(target_path)
        elif ext in ['xlsx', 'xls']:
            try:
                df = pd.read_excel(target_path, engine='openpyxl')
            except Exception:
                df = pd.read_excel(target_path) # Fallback engine
        elif ext == 'parquet': df = pd.read_parquet(target_path)
        elif ext == 'json':
            with open(target_path, 'r') as f: df = pd.json_normalize(json.load(f))
        elif ext in ['sqlite', 'db']:
            conn = sqlite3.connect(target_path)
            tables = pd.read_sql("SELECT name FROM sqlite_master WHERE type='table';", conn)
            df = pd.read_sql(f"SELECT * FROM {tables['name'][0]}", conn) if not tables.empty else pd.DataFrame()
            conn.close()
        else:
            df = pd.read_csv(target_path)

        df.columns = df.columns.astype(str).str.strip()

        # --- PRESERVE STRING FORMATTING ON ZIP & PHONE COLUMNS WHEN READING CSVs ---
        for col_c in df.columns:
            c_low = str(col_c).lower()
            if any(k in c_low for k in ['zip', 'postal']) and pd.api.types.is_numeric_dtype(df[col_c]):
                df[col_c] = df[col_c].apply(lambda v: str(int(v)).zfill(5) if pd.notnull(v) else np.nan)
            elif any(k in c_low for k in ['phone', 'contact', 'tel']) and pd.api.types.is_numeric_dtype(df[col_c]):
                df[col_c] = df[col_c].apply(lambda v: str(int(v)) if pd.notnull(v) else np.nan)

        # Convert any Inf/-Inf to NaN, so that the .fillna("") command below can safely turn them into strings
        df = df.replace([np.inf, -np.inf], np.nan)

        if search_query:
            math_match = re.match(r'^([<>]=?|=)\s*(-?\d+(\.\d+)?)$', search_query.strip())
            if math_match:
                op, val_str = math_match.group(1), math_match.group(2)
                val = float(val_str)
                num_cols = df.select_dtypes(include='number').columns
                if len(num_cols) > 0:
                    if op == '<': mask = (df[num_cols] < val).any(axis=1)
                    elif op == '<=': mask = (df[num_cols] <= val).any(axis=1)
                    elif op == '>': mask = (df[num_cols] > val).any(axis=1)
                    elif op == '>=': mask = (df[num_cols] >= val).any(axis=1)
                    elif op == '=': mask = (df[num_cols] == val).any(axis=1)
                    df = df[mask]
            else:
                try:
                    mask = df.astype(str).apply(lambda row: row.str.contains(search_query, case=False, na=False, regex=True)).any(axis=1)
                except re.error:
                    mask = df.astype(str).apply(lambda row: row.str.contains(search_query, case=False, na=False, regex=False)).any(axis=1)
                df = df[mask]

        total_rows = len(df)
        total_pages = max(1, (total_rows + page_size - 1) // page_size)

        start_idx = (page - 1) * page_size
        end_idx = min(start_idx + page_size, total_rows)

        # 1. Slice the dataframe for the current page
        slice_df = df.iloc[start_idx:end_idx].copy()

        dirt_flags = {i: {} for i in range(len(slice_df))}

        # A. Flag Nulls (Deep Red)
        for col in slice_df.columns:
            null_mask = slice_df[col].astype(str).str.strip().str.lower().isin(['', 'nan', 'null', 'n/a', 'na', 'none', '-']) | slice_df[col].isnull()
            for i, is_null in enumerate(null_mask):
                if is_null: dirt_flags[i][col] = 'null'

        # B. Flag Visual Dirt / Trapped Arrays (Neon Purple)
        def check_visual_dirt(val):
            s = str(val).strip()
            if s.startswith('[') and s.endswith(']'): return True
            if s.startswith('{') and s.endswith('}'): return True
            if '\ufffd' in s or 'CORRUPTED_BINARY_BLOB' in s: return True
            return False

        text_cols = slice_df.select_dtypes(include=['object', 'string']).columns
        for col in text_cols:
            vis_mask = slice_df[col].apply(check_visual_dirt)
            for i, is_dirty in enumerate(vis_mask):
                if is_dirty and col not in dirt_flags[i]: dirt_flags[i][col] = 'visual'

        # C. Flag Outliers / Domain Violations (Amber)
        num_cols = slice_df.select_dtypes(include=[np.number]).columns
        for col in num_cols:
            if df[col].median() > 0:
                neg_mask = slice_df[col] < 0
                for i, is_neg in enumerate(neg_mask):
                    if is_neg and col not in dirt_flags[i]: dirt_flags[i][col] = 'outlier'
            if len(df[col].dropna()) > 3 and df[col].std() > 0:
                mean, std = df[col].mean(), df[col].std()
                z_mask = np.abs((slice_df[col] - mean) / std) > 3.0
                for i, is_out in enumerate(z_mask):
                    if is_out and col not in dirt_flags[i]: dirt_flags[i][col] = 'outlier'

        # --- SAFE SERIALIZATION FIX ---
        datetime_cols = slice_df.select_dtypes(include=['datetime64', 'datetimetz']).columns
        for col in datetime_cols:
            slice_df[col] = slice_df[col].astype(str).replace({'NaT': '', 'nan': ''})

        slice_df = slice_df.fillna("")

        records = slice_df.to_dict(orient="records")
        for i, (idx, row) in enumerate(slice_df.iterrows()):
            records[i]['_row_id'] = idx
            records[i]['_dirt_flags'] = dirt_flags[i]  # Inject Heatmap coordinates to React

        return jsonify({
            "filename": filename,
            "columns": list(df.columns),
            "total_rows": total_rows,
            "total_pages": total_pages,
            "current_page": page,
            "page_size": page_size,
            "data": records
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/undo-action', methods=['POST'])
def undo_last_action():
    data = request.json or {}
    filename = data.get('file')
    if not filename: return jsonify({"error": "Missing file parameter"}), 400

    safe_base = os.path.splitext(filename)[0].replace("full_cleaned_", "")
    clean_filename = filename.replace("full_cleaned_", "")
    staged_path = os.path.join(UPLOAD_DIR, clean_filename)
    processed_path = os.path.join(PROCESSED_DIR, f"full_cleaned_{clean_filename}")
    processed_csv = os.path.join(PROCESSED_DIR, f"full_cleaned_{safe_base}.csv")
    processed_db = os.path.join(PROCESSED_DIR, f"full_cleaned_{safe_base}.sqlite")

    target_path = None
    if os.path.exists(processed_path): target_path = processed_path
    elif os.path.exists(processed_csv): target_path = processed_csv
    elif os.path.exists(processed_db): target_path = processed_db
    elif os.path.exists(staged_path): target_path = staged_path

    if not target_path:
        return jsonify({"error": f"File {filename} not found"}), 404

    backup_path = f"{target_path}.bak"
    if os.path.exists(backup_path):
        try:
            shutil.copy2(backup_path, target_path)
            diag_cache_path = os.path.join(AUDIT_DIR, safe_base, "diagnostic_cache.json")
            if os.path.exists(diag_cache_path):
                os.remove(diag_cache_path)
            print(f"⏪ [Undo Engine] Granular undo executed for {filename}.")

            log_manual_audit(filename, {
                "action": "manual_undo",
                "column": "Dataset",
                "status": "Success",
                "details": "Human reverted the file to its previous state using the Undo stack.",
                "timestamp": str(datetime.now())
            })

            return jsonify({"message": "Successfully reverted to previous state"}), 200
        except Exception as e:
            return jsonify({"error": f"Failed to restore backup: {str(e)}"}), 500
    else:
        return jsonify({"error": "No previous undo state exists for this file"}), 404

@app.route('/api/edit-action', methods=['POST'])
def apply_manual_edit():
    data = request.json or {}
    filename = data.get('file')
    action = data.get('action')
    params = data.get('params', {})

    if not filename or not action:
        return jsonify({"error": "Missing file or action parameter"}), 400

    safe_base = os.path.splitext(filename)[0]
    staged_path = os.path.join(UPLOAD_DIR, filename)
    processed_path = os.path.join(PROCESSED_DIR, f"full_cleaned_{filename}")
    processed_csv = os.path.join(PROCESSED_DIR, f"full_cleaned_{safe_base}.csv")
    processed_db = os.path.join(PROCESSED_DIR, f"full_cleaned_{safe_base}.sqlite")

    target_path = None
    if os.path.exists(processed_path): target_path = processed_path
    elif os.path.exists(processed_csv): target_path = processed_csv
    elif os.path.exists(processed_db): target_path = processed_db
    elif os.path.exists(staged_path): target_path = staged_path

    if not target_path:
        return jsonify({"error": f"File {filename} not found"}), 404

    try:
        ext = target_path.rsplit('.', 1)[1].lower() if '.' in target_path else ''
        if ext == 'csv': df = pd.read_csv(target_path)
        elif ext in ['xlsx', 'xls']: df = pd.read_excel(target_path)
        elif ext == 'parquet': df = pd.read_parquet(target_path)
        elif ext == 'json':
            with open(target_path, 'r') as f: df = pd.json_normalize(json.load(f))
        elif ext in ['sqlite', 'db']:
            conn = sqlite3.connect(target_path)
            tables = pd.read_sql("SELECT name FROM sqlite_master WHERE type='table';", conn)
            df = pd.read_sql(f"SELECT * FROM {tables['name'][0]}", conn)
            conn.close()
        else:
            df = pd.read_csv(target_path)

        col = params.get('col')

        if action == 'replace_value' and col in df.columns:
            old_val = params.get('old_val', '')
            new_val = params.get('new_val', '')
            if df[col].dtype == 'object' or pd.api.types.is_string_dtype(df[col]):
                df[col] = df[col].astype(str).str.replace(r'^\s+|\s+$', '', regex=True)
                df[col] = df[col].replace(str(old_val).strip(), str(new_val).strip())
            else:
                try:
                    typed_old = type(df[col].dropna().iloc[0])(old_val)
                    df[col] = df[col].replace(typed_old, new_val)
                except:
                    df[col] = df[col].replace(old_val, new_val)

        elif action == 'fill_null' and col in df.columns:
            fill_val = params.get('fill_val', '')
            df[col] = df[col].fillna(fill_val)
            df[col] = df[col].replace("", fill_val)

        elif action == 'drop_invalid' and col in df.columns:
            condition = params.get('condition')
            if condition == 'negative' and pd.api.types.is_numeric_dtype(df[col]):
                df = df[pd.to_numeric(df[col], errors='coerce') >= 0]
            elif condition == 'null':
                df = df.dropna(subset=[col])
                if pd.api.types.is_string_dtype(df[col]) or df[col].dtype == 'object':
                    df = df[~df[col].astype(str).str.strip().str.lower().isin(['', 'nan', 'null', 'none'])]

        elif action == 'rename_col' and col in df.columns:
            new_name = params.get('new_name')
            if new_name:
                df = df.rename(columns={col: new_name})

        elif action == 'drop_col' and col in df.columns:
            df = df.drop(columns=[col])

        elif action == 'change_type' and col in df.columns:
            new_type = params.get('new_type')
            if new_type == 'numeric':
                df[col] = pd.to_numeric(df[col], errors='coerce')
            elif new_type == 'string':
                df[col] = df[col].astype(str)
            elif new_type == 'boolean':
                df[col] = df[col].astype(bool)

        elif action == 'split_column' and col in df.columns:
            delimiter = params.get('delimiter', ',')
            new_col_1 = params.get('new_col_1')
            new_col_2 = params.get('new_col_2')
            if new_col_1 and new_col_2:
                split_df = df[col].astype(str).str.split(delimiter, n=1, expand=True)
                if split_df.shape[1] == 2:
                    df[new_col_1] = split_df[0]
                    df[new_col_2] = split_df[1]
                else:
                    df[new_col_1] = split_df[0]
                    df[new_col_2] = ''

        elif action == 'merge_columns' and col in df.columns:
            col2 = params.get('col2')
            delimiter = params.get('delimiter', '')
            new_col_name = params.get('new_col_name')
            if col2 in df.columns and new_col_name:
                df[new_col_name] = df[col].astype(str) + delimiter + df[col2].astype(str)

        elif action == 'cross_column_math' and col in df.columns:
            col2 = params.get('col2')
            operator = params.get('operator')
            new_col_name = params.get('new_col_name')
            if col2 in df.columns and new_col_name:
                s1 = pd.to_numeric(df[col], errors='coerce')
                s2 = pd.to_numeric(df[col2], errors='coerce')
                if operator == '+': df[new_col_name] = s1 + s2
                elif operator == '-': df[new_col_name] = s1 - s2
                elif operator == '*': df[new_col_name] = s1 * s2
                elif operator == '/':
                    df[new_col_name] = np.where(s2 == 0, np.nan, s1 / s2)

        create_backup(target_path)

        if ext in ['csv', 'txt', 'json', 'xml']: df.to_csv(target_path, index=False)
        elif ext in ['xlsx', 'xls']: df.to_excel(target_path, index=False, engine='openpyxl')
        elif ext == 'parquet': df.to_parquet(target_path)
        elif ext in ['sqlite', 'db']:
            conn = sqlite3.connect(target_path)
            df.to_sql("cleaned_data", conn, if_exists="replace", index=False)
            conn.close()
        else: df.to_csv(target_path, index=False)

        log_manual_audit(filename, {
            "action": "manual_bulk_edit",
            "column": str(col),
            "status": "Success",
            "details": f"Human forcefully applied '{action}' with parameters: {params}",
            "timestamp": str(datetime.now())
        })

        return jsonify({"message": f"Successfully applied bulk edit '{action}' on {filename}"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/edit-cell', methods=['POST'])
def apply_cell_edit():
    data = request.json or {}
    filename = data.get('file')
    row_index = data.get('row_index')
    true_row_id = data.get('true_row_id')
    col_name = data.get('col')
    new_val = data.get('new_val')

    if not filename or not col_name or (row_index is None and true_row_id is None):
        return jsonify({"error": "Missing parameters"}), 400

    staged_path = os.path.join(UPLOAD_DIR, filename)
    processed_path = os.path.join(PROCESSED_DIR, f"full_cleaned_{filename}")

    target_path = processed_path if os.path.exists(processed_path) else (staged_path if os.path.exists(staged_path) else None)
    if not target_path:
        return jsonify({"error": f"File {filename} not found"}), 404

    try:
        ext = target_path.rsplit('.', 1)[1].lower() if '.' in target_path else ''
        if ext == 'csv': df = pd.read_csv(target_path)
        elif ext in ['xlsx', 'xls']: df = pd.read_excel(target_path)
        elif ext == 'parquet': df = pd.read_parquet(target_path)
        elif ext == 'json':
            with open(target_path, 'r') as f: df = pd.json_normalize(json.load(f))
        elif ext in ['sqlite', 'db']:
            conn = sqlite3.connect(target_path)
            tables = pd.read_sql("SELECT name FROM sqlite_master WHERE type='table';", conn)
            df = pd.read_sql(f"SELECT * FROM {tables['name'][0]}", conn)
            conn.close()
        else:
            df = pd.read_csv(target_path)

        if col_name in df.columns:
            if true_row_id is not None:
                actual_idx = true_row_id
            else:
                actual_idx = df.index[int(row_index)]

            col_type = df[col_name].dtype
            if pd.api.types.is_numeric_dtype(col_type):
                if new_val == '' or new_val is None or str(new_val).lower() == 'nan':
                    new_val = np.nan
                else:
                    new_val = pd.to_numeric(new_val)
            elif pd.api.types.is_bool_dtype(col_type):
                new_val = str(new_val).strip().lower() in ['true', '1', 'yes', 'y']

            df.at[actual_idx, col_name] = new_val

        create_backup(target_path)

        if ext in ['csv', 'txt', 'json', 'xml']: df.to_csv(target_path, index=False)
        elif ext in ['xlsx', 'xls']: df.to_excel(target_path, index=False, engine='openpyxl')
        elif ext == 'parquet': df.to_parquet(target_path)
        elif ext in ['sqlite', 'db']:
            conn = sqlite3.connect(target_path)
            df.to_sql("cleaned_data", conn, if_exists="replace", index=False)
            conn.close()
        else: df.to_csv(target_path, index=False)

        log_manual_audit(filename, {
            "action": "manual_cell_edit",
            "column": str(col_name),
            "status": "Success",
            "details": f"Human directly overwrote row {actual_idx} to '{new_val}'",
            "timestamp": str(datetime.now())
        })

        return jsonify({"message": f"Successfully updated cell, col '{col_name}'"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

def run_gatekeeper_sieve(df):
    """
    Universal Post-Clean Mathematical Gatekeeper:
    Uses the exact same vectorized mathematical sieves as ingestion to detect
    every single-cell or column-wide anomaly and generate natural language Copilot prompts.
    """
    leftovers = []
    quick_fixes = []
    xray = {}
    ugly_scores = pd.Series(0, index=df.index)

    # 1. File-level duplicate check
    try:
        dupes = int(df.duplicated().sum())
    except TypeError:
        dupes = int(df.astype(str).duplicated().sum())
    if dupes > 0:
        leftovers.append(f"[Structural] Duplicates: Found {dupes} identical rows.")
        quick_fixes.append("Drop duplicate rows from the dataset")

    for col in df.columns:
        if str(col).endswith('_is_missing') or str(col).endswith('_is_imputed') or str(col).endswith('_is_outlier'):
            continue

        col_meta = {}
        col_lower = str(col).lower()

        # A. Native Missing Values & 100% Wiped Column Check (Provenance-Aware)
        nulls = int(df[col].isnull().sum())
        has_provenance = (f"{col}_is_missing" in df.columns) or (f"{col}_is_imputed" in df.columns)
        if len(df) > 0 and nulls == len(df):
            col_meta["completely_wiped_column"] = True
            leftovers.append(f"[CRITICAL] Destroyed Column: '{col}' is 100% empty/NULL ({nulls}/{len(df)} rows missing). Click Undo or Re-Stage.")
            quick_fixes.append(f"Drop completely empty column '{col}' or click Undo to restore")
        elif nulls > 0 and not has_provenance:
            col_meta["untracked_missing_count"] = nulls
            ugly_scores += df[col].isnull().astype(int)
            leftovers.append(f"[Structural] Untracked Missing Data: '{col}' lacks {nulls} values with no provenance flag.")
            if pd.api.types.is_numeric_dtype(df[col]) and not any(k in col_lower for k in ['id', 'zip', 'postal', 'phone', 'code']):
                quick_fixes.append(f"Impute missing values in '{col}' using median")
            else:
                quick_fixes.append(f"Flag missing values on '{col}' to preserve provenance")

        # B. Numeric Sieves (Negatives, Outliers, & Float-Corrupted ZIP/Phone)
        if pd.api.types.is_numeric_dtype(df[col]):
            valid_num = df[col].dropna()
            if len(valid_num) > 0:
                col_meta["min"] = float(valid_num.min())
                col_meta["max"] = float(valid_num.max())
                neg_count = int((valid_num < 0).sum())
                if neg_count > 0 and valid_num.median() > 0:
                    col_meta["negative_values_count"] = neg_count
                    ugly_scores += (df[col].fillna(0) < 0).astype(int) * 2
                    leftovers.append(f"[Semantic] Invalid Domain: '{col}' contains {neg_count} negative values in a positive domain.")
                    quick_fixes.append(f"Quarantine invalid negative values in '{col}'")

                if 0.0 <= valid_num.median() <= 1.0 and any(k in col_lower for k in ['risk', 'prob', 'rate', 'margin']) and (valid_num > 1.0).any():
                    prob_outliers = int((valid_num > 1.0).sum())
                    col_meta["probability_domain_violations"] = prob_outliers
                    ugly_scores += (df[col].fillna(0) > 1.0).astype(int) * 3
                    leftovers.append(f"[Semantic] Probability Domain Violation: '{col}' contains {prob_outliers} values > 1.0 (e.g. {valid_num[valid_num > 1.0].iloc[0]}).")
                    quick_fixes.append(f"Quarantine statistical outliers in '{col}'")
                elif len(valid_num) > 3 and valid_num.std() > 0:
                    from scipy import stats
                    z_scores = np.abs(stats.zscore(valid_num))
                    outlier_count = int((z_scores > 3.0).sum())
                    if outlier_count > 0:
                        col_meta["extreme_outliers_count"] = outlier_count
                        leftovers.append(f"[Contextual] Outliers: '{col}' has {outlier_count} extreme values (Z-Score > 3).")
                        quick_fixes.append(f"Quarantine statistical outliers in '{col}'")

                if any(k in col_lower for k in ['zip', 'postal']):
                    col_meta["float_corrupted_zipcode"] = True
                    leftovers.append(f"[Structural] Format Corruption: '{col}' is stored as numeric/float, losing leading zeros.")
                    quick_fixes.append(f"Standardize '{col}' to a 5-digit zero-padded string")
                elif any(k in col_lower for k in ['phone', 'contact', 'tel']):
                    col_meta["float_corrupted_phone"] = True
                    leftovers.append(f"[Structural] Format Corruption: '{col}' is stored as float with decimal artifacts.")
                    quick_fixes.append(f"Format '{col}' as a clean phone string without decimals")

        # C. String / Object Mathematical Sieves
        if pd.api.types.is_string_dtype(df[col]) or df[col].dtype == 'object':
            s_raw = df[col].dropna().astype(str)
            if not s_raw.empty:
                s_stripped = s_raw.str.strip()

                # C1. Hidden Whitespace
                ws_mask = s_raw.str.len() > s_stripped.str.len()
                if ws_mask.any():
                    col_meta["has_hidden_whitespace"] = True
                    ugly_scores.loc[s_raw.index] += ws_mask.astype(int)
                    leftovers.append(f"[Semantic] Formatting: '{col}' contains hidden leading/trailing whitespaces.")

                # C2. Trapped JSON Arrays / Objects
                has_arrays = s_stripped.str.contains(r'^\[.*\]$|^{.*}$', regex=True)
                if has_arrays.any():
                    col_meta["has_nested_arrays_or_objects"] = True
                    ugly_scores.loc[s_raw.index] += has_arrays.astype(int) * 3
                    leftovers.append(f"[Structural] Nested Data: '{col}' contains trapped arrays or objects that must be flattened.")
                    quick_fixes.append(f"Flatten nested arrays in '{col}'")

                # C3. Mojibake / Corrupted Control Characters
                has_corrupted = s_raw.str.contains('[\ufffd\x00-\x1f]', regex=True)
                if has_corrupted.any():
                    col_meta["has_corrupted_characters"] = True
                    ugly_scores.loc[s_raw.index] += has_corrupted.astype(int) * 5
                    leftovers.append(f"[Semantic] Encoding Dirt: '{col}' contains corrupted characters.")

                # C4. Symbol-Trapped Numerics ($193.77, $117,000, 23%) & Single-Cell Type Mixing ('Missing', 'TBD')
                coerced_raw = pd.to_numeric(s_stripped, errors='coerce')
                raw_failures = s_stripped[coerced_raw.isna()]

                symbol_mask = s_stripped.str.contains(r'[$€£¥%]', regex=True, na=False)
                s_sym_stripped = s_stripped.str.replace(r'[$€£¥%,\s]', '', regex=True)
                coerced_sym = pd.to_numeric(s_sym_stripped, errors='coerce')
                valid_sym_ratio = coerced_sym.notna().mean()

                if symbol_mask.any() and valid_sym_ratio > 0.50:
                    samples = s_stripped[symbol_mask].unique()[:3].tolist()
                    col_meta["trapped_currency_or_percent"] = samples
                    ugly_scores.loc[s_raw.index] += symbol_mask.astype(int) * 3
                    leftovers.append(f"[Semantic] Trapped Numeric/Currency: '{col}' is stored as text with symbols {samples} blocking math.")
                    if s_stripped.str.contains('%', regex=False).any():
                        quick_fixes.append(f"Extract numeric values from percentage strings in '{col}'")
                    else:
                        quick_fixes.append(f"Clean currency symbols and cast '{col}' to numeric")

                    still_failing = s_stripped[coerced_sym.isna()]
                    if not still_failing.empty:
                        bad_tokens = still_failing.unique()[:3].tolist()
                        col_meta["unparseable_text_in_numeric"] = bad_tokens
                        leftovers.append(f"[Semantic] Type Mixing: '{col}' also contains unparseable text tokens {bad_tokens}.")
                elif not raw_failures.empty and len(raw_failures) < len(s_stripped):
                    bad_vals = raw_failures.unique()[:3].tolist()
                    col_meta["numeric_coercion_failures"] = bad_vals
                    ugly_scores.loc[s_raw.index] += coerced_raw.isna().astype(int) * 3
                    leftovers.append(f"[Semantic] Type Mixing: '{col}' is mostly numeric but contains text {bad_vals}.")
                    quick_fixes.append(f"Wipe text domain violations in '{col}' and convert to numeric")
                else:
                    # Pure text column: check for disguised null strings ('Missing', 'TBD', 'N/A', 'Unknown')
                    disguised_mask = s_stripped.str.lower().isin(['missing', 'tbd', 'n/a', 'na', 'null', 'none'])
                    if disguised_mask.any():
                        bad_tokens = s_stripped[disguised_mask].unique()[:3].tolist()
                        col_meta["disguised_null_strings"] = bad_tokens
                        ugly_scores.loc[s_raw.index] += disguised_mask.astype(int) * 2
                        leftovers.append(f"[Semantic] Disguised Nulls: '{col}' contains placeholder strings {bad_tokens}.")

                # C5. Unpadded ZIP or Float-String Artifacts ('8756' or '8756.0')
                if any(k in col_lower for k in ['zip', 'postal']):
                    bad_zip = s_stripped.str.endswith('.0') | (s_stripped.str.isdigit() & (s_stripped.str.len() < 5))
                    if bad_zip.any():
                        col_meta["unpadded_zipcode"] = s_stripped[bad_zip].unique()[:3].tolist()
                        ugly_scores.loc[s_raw.index] += bad_zip.astype(int) * 2
                        leftovers.append(f"[Structural] Unpadded Postal Code: '{col}' has values missing leading zeros or with '.0' decimals.")
                        quick_fixes.append(f"Standardize '{col}' to a 5-digit zero-padded string")
                elif any(k in col_lower for k in ['phone', 'contact', 'tel']):
                    bad_phone = s_stripped.str.endswith('.0')
                    if bad_phone.any():
                        col_meta["float_string_phone"] = s_stripped[bad_phone].unique()[:3].tolist()
                        leftovers.append(f"[Structural] Float Artifact: '{col}' contains trailing '.0' decimals.")
                        quick_fixes.append(f"Format '{col}' as a clean phone number string")

                # C6. Case Inconsistency ('eur' vs 'EUR', 'north' vs 'NORTH')
                if s_stripped.nunique() > s_stripped.str.lower().nunique():
                    col_meta["case_inconsistency"] = s_stripped.unique()[:4].tolist()
                    leftovers.append(f"[Contextual] Casing Fragmentation: '{col}' has inconsistent capitalization across identical categories.")
                    quick_fixes.append(f"Standardize text casing in '{col}' to Title Case or Upper Case")

                # C7. Cross-Column Category Mismatch Sieve (e.g., 'prod_name' prefix vs 'category')
                if any(k in col_lower for k in ['cat', 'type', 'dept', 'department']) and 1 < s_stripped.nunique() <= 25:
                    name_cols = [c for c in df.columns if any(nk in str(c).lower() for nk in ['name', 'title', 'desc', 'item']) and c != col]
                    for ncol in name_cols:
                        first_words = df[ncol].dropna().astype(str).str.strip().str.split().str[0]
                        valid_cats = set(s_stripped.str.lower().unique())
                        matching_prefix_mask = first_words.str.lower().isin(valid_cats)
                        if matching_prefix_mask.mean() > 0.50:
                            mismatch_count = int((first_words.loc[s_stripped.index].str.lower() != s_stripped.str.lower()).sum())
                            if mismatch_count > 0:
                                col_meta["cross_column_category_mismatch"] = mismatch_count
                                leftovers.append(f"[Semantic] Cross-Column Mismatch: '{col}' disagrees with '{ncol}' in {mismatch_count} rows.")
                                quick_fixes.append(f"Align mismatched categories in '{col}' using '{ncol}'")

                # C8. Abbreviated Token Sieve (Catches 'Elec. Item 2', 'Furn.', 'H.R.')
                if s_stripped.str.contains(r'\bElec\.|\bFurn\.|H\.R\.', regex=True, na=False).any():
                    col_meta["has_unexpanded_abbreviations"] = True
                    leftovers.append(f"[Semantic] Unexpanded Abbreviations: '{col}' contains abbreviated tokens (e.g. 'Elec.', 'Furn.', 'H.R.').")
                    if s_stripped.str.contains(r'\bElec\.', regex=True, na=False).any():
                        quick_fixes.append(f"Replace 'Elec.' with 'Electronics' in '{col}'")
                    if s_stripped.str.contains(r'H\.R\.', regex=True, na=False).any():
                        quick_fixes.append(f"Replace 'H.R.' with 'HR' in '{col}'")

        if col_meta:
            xray[col] = col_meta

    # Deduplicate quick fixes while preserving order
    deduped_fixes = list(dict.fromkeys(quick_fixes))
    return leftovers, deduped_fixes, xray, ugly_scores

@app.route('/api/rescore', methods=['POST'])
def rescore_dataset():
    data = request.json or {}
    filename = data.get('file')

    if not filename:
        return jsonify({"error": "Missing file parameter"}), 400

    safe_base = os.path.splitext(filename)[0]
    staged_path = os.path.join(UPLOAD_DIR, filename)
    processed_path = os.path.join(PROCESSED_DIR, f"full_cleaned_{filename}")
    processed_csv = os.path.join(PROCESSED_DIR, f"full_cleaned_{safe_base}.csv")
    processed_db = os.path.join(PROCESSED_DIR, f"full_cleaned_{safe_base}.sqlite")

    target_path = None
    if os.path.exists(processed_path): target_path = processed_path
    elif os.path.exists(processed_csv): target_path = processed_csv
    elif os.path.exists(processed_db): target_path = processed_db
    elif os.path.exists(staged_path): target_path = staged_path

    if not target_path:
        return jsonify({"error": f"File {filename} not found"}), 404

    try:
        ext = target_path.rsplit('.', 1)[1].lower() if '.' in target_path else ''
        if ext == 'csv' or ext == 'txt': df_clean = pd.read_csv(target_path)
        elif ext in ['xlsx', 'xls']: df_clean = pd.read_excel(target_path)
        elif ext == 'parquet': df_clean = pd.read_parquet(target_path)
        elif ext in ['sqlite', 'db', 'sql']:
            conn = sqlite3.connect(target_path)
            tables = pd.read_sql("SELECT name FROM sqlite_master WHERE type='table';", conn)
            df_clean = pd.read_sql(f"SELECT * FROM {tables['name'][0]}", conn) if not tables.empty else pd.DataFrame()
            conn.close()
        elif ext == 'json':
            with open(target_path, 'r') as f: df_clean = pd.json_normalize(json.load(f))
        else: df_clean = pd.read_csv(target_path)

        # --- LOAD TRUE RAW ARCHIVE IF AVAILABLE FOR ACCURATE BEFORE/AFTER & RETENTION ---
        raw_archive = os.path.join(AUDIT_DIR, safe_base, f"{safe_base}_raw.csv")
        if os.path.exists(raw_archive):
            try: df_raw = pd.read_csv(raw_archive)
            except: df_raw = df_clean.copy()
        else:
            df_raw = df_clean.copy()

        # Preserve string formatting on padded ZipCodes and Phones when reading CSVs
        for zcol in df_clean.columns:
            z_low = str(zcol).lower()
            if any(k in z_low for k in ['zip', 'postal']) and pd.api.types.is_numeric_dtype(df_clean[zcol]):
                df_clean[zcol] = df_clean[zcol].apply(lambda v: str(int(v)).zfill(5) if pd.notnull(v) else np.nan)
            elif any(k in z_low for k in ['phone', 'contact', 'tel']) and pd.api.types.is_numeric_dtype(df_clean[zcol]):
                df_clean[zcol] = df_clean[zcol].apply(lambda v: str(int(v)) if pd.notnull(v) else np.nan)

        # Count safely quarantined rows so valid quarantine is never penalized as silent data loss
        quarantine_path = os.path.join(PROCESSED_DIR, f"quarantined_records_{safe_base}.csv")
        q_count = 0
        if os.path.exists(quarantine_path):
            try: q_count = len(pd.read_csv(quarantine_path))
            except: q_count = 0

        validator = DataQualityValidator()
        report = validator.validate_dataset(df_raw, df_clean, quarantined_count=q_count)

        leftovers, deterministic_fixes, gatekeeper_xray, _ = run_gatekeeper_sieve(df_clean)

        # Deduct 1.5 points per active Gatekeeper action fix (symbol traps, negative domain, float artifacts)
        # so the Quality Score dynamically rises as the user cleans each Gatekeeper chip!
        gatekeeper_penalty = min(15.0, len(deterministic_fixes) * 1.5)
        report["final_score"] = round(max(0.0, report["final_score"] - gatekeeper_penalty), 2)

        report["residual_dirt"] = leftovers
        report["deterministic_fixes"] = deterministic_fixes

        queue = TaskQueue(db_path=os.path.join(SYSTEM_WORKSPACE, "task_queue.db"))
        clean_fname = filename.replace("full_cleaned_", "")
        if report.get("final_score", 0) >= 90.0:
            queue.update_file_status(clean_fname, "COMPLETED")
            ui_status = "Sanitized"
        else:
            queue.update_file_status(clean_fname, "UNRESOLVED")
            ui_status = "Unresolved"

        return jsonify({
            "filename": filename,
            "status": ui_status,
            "quality_report": report
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/audit-log', methods=['GET'])
def get_audit_log():
    """Fetches the specific audit trail and quarantine metrics for the UI Editor."""
    filename = request.args.get('file')
    if not filename:
        return jsonify({"error": "Missing file parameter"}), 400

    safe_base = os.path.splitext(filename)[0]
    audit_path = os.path.join(AUDIT_DIR, f"audit_log_{safe_base}.json")
    quarantine_path = os.path.join(PROCESSED_DIR, f"quarantined_records_{safe_base}.csv")

    audit_data = []
    if os.path.exists(audit_path):
        try:
            with open(audit_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                audit_data = data.get("audit_trail", [])
        except Exception as e:
            print(f" Failed to read audit log: {e}")

    quarantine_count = 0
    if os.path.exists(quarantine_path):
        try:
            with open(quarantine_path, 'r', encoding='utf-8', errors='ignore') as f:
                quarantine_count = sum(1 for _ in f) - 1 # Subtract header
        except Exception as e:
            print(f" Failed to read quarantine file: {e}")

    return jsonify({
        "filename": filename,
        "quarantine_file": f"quarantined_records_{safe_base}.csv" if quarantine_count > 0 else None,
        "quarantine_count": max(0, quarantine_count),
        "audit_trail": audit_data
    }), 200

@app.route('/api/bypass-upload', methods=['POST'])
def bypass_upload():
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400

    file = request.files['file']
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        save_path = os.path.join(PROCESSED_DIR, f"full_cleaned_{filename}")
        file.save(save_path)

        queue = TaskQueue(db_path=os.path.join(SYSTEM_WORKSPACE, "task_queue.db"))
        queue.add_file_to_queue(filename, [])
        queue.update_file_status(filename, "COMPLETED")

        log_manual_audit(filename, {
            "action": "bypass_import",
            "column": "Dataset",
            "status": "Success",
            "details": "Human explicitly bypassed the AI Swarm and imported a pre-sanitized file.",
            "timestamp": str(datetime.now())
        })

        print(f"⏩ [Bypass Import] File '{filename}' directly imported to processed_ready/ as Sanitized.")
        return jsonify({
            "message": f"File '{filename}' successfully imported directly as Sanitized.",
            "filename": filename,
            "path": save_path
        }), 200
    else:
        return jsonify({'error': 'Invalid file format'}), 400

@app.route('/api/hitl/pending', methods=['GET'])
def get_hitl_pending():
    filename = request.args.get('file')
    if not filename:
        return jsonify({"error": "Missing file parameter"}), 400

    queue = TaskQueue(db_path=os.path.join(SYSTEM_WORKSPACE, "task_queue.db"))
    try:
        with queue._get_connection() as conn:
            cur = conn.execute("SELECT pending_tasks FROM task_queue WHERE filename=?", (filename,))
            row = cur.fetchone()
            if row and row[0]:
                tasks = json.loads(row[0])
                actions = []
                if isinstance(tasks, list) and len(tasks) > 0:
                    actions = tasks[0].get("actions", [])
                return jsonify({"actions": actions}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    return jsonify({"actions": []}), 200

def _get_fast_schema(filepath):
    """Instantly grabs the column names without loading the whole file into memory."""
    try:
        ext = filepath.rsplit('.', 1)[1].lower() if '.' in filepath else ''
        if ext in ['csv', 'txt']: return list(pd.read_csv(filepath, nrows=0).columns)
        elif ext in ['xlsx', 'xls']: return list(pd.read_excel(filepath, nrows=0).columns)
        elif ext == 'parquet': return list(pd.read_parquet(filepath).columns)
        elif ext in ['sqlite', 'db']:
            conn = sqlite3.connect(filepath)
            tables = pd.read_sql("SELECT name FROM sqlite_master WHERE type='table';", conn)
            schema = list(pd.read_sql(f"SELECT * FROM {tables['name'][0]} LIMIT 0", conn).columns) if not tables.empty else []
            conn.close()
            return schema
    except: pass
    return []

# =====================================================================
# --- ENDPOINTS (HITL & COPILOT) ---
# =====================================================================

@app.route('/api/hitl/approve', methods=['POST'])
def hitl_approve():
    data = request.json or {}
    filename = data.get('file')
    actions_from_ui = data.get('actions', [])

    if not filename: return jsonify({"error": "Missing file parameter"}), 400

    raw_filepath = os.path.join(UPLOAD_DIR, filename)
    final_actions = []
    batched_directives = []

    # 1. Collect all human instructions into a single batch
    for act in actions_from_ui:
        if not isinstance(act, dict):
            continue
        decision = act.get('decision')
        if decision == 'reject': continue

        human_directive = act.get('feedback', '').strip() or act.get('selected_option', '').strip()

        if human_directive:
            col_target = act.get('col', 'Unknown')
            batched_directives.append(f"[Target: {col_target}] {human_directive}")
        else:
            final_actions.append(act)

   # 2. Execute ONE single Master Orchestrator call to translate directives into JSON
    if batched_directives:
        combined_prompt = " | ".join(batched_directives)
        print(f"\n[Agentic Steering] Translating BATCHED human directives for {filename}: '{combined_prompt}'")
        try:
            schema = _get_fast_schema(raw_filepath)
            new_actions = swarm.run_orchestrator_agent(filename, combined_prompt, target_col="Multiple Fields", hitl_question="Batched HITL Execution", schema=schema)
            if isinstance(new_actions, list):
                final_actions.extend(new_actions)
        except Exception as e:
            print(f"[Agentic Steering] Failed to parse revised action. Error: {e}")

    master_recipe = {"actions": final_actions}

    # 3. Queue the task instead of blocking the UI!
    print(f"\n[Queue Manager] Added {filename} to background processing queue with {len(final_actions)} steered action(s).")

    queue = TaskQueue(db_path=os.path.join(SYSTEM_WORKSPACE, "task_queue.db"))

    # Update the database. The background worker will pick it up automatically.
    with queue._get_connection() as conn:
        conn.execute("UPDATE task_queue SET status='HITL_APPROVED', pending_tasks=? WHERE filename=?",
                     (json.dumps(master_recipe), filename))
        conn.commit()

    return jsonify({"message": "Successfully queued for background processing.", "new_status": "Processing"}), 200

@app.route('/api/editor-copilot', methods=['POST', 'OPTIONS'])
def editor_copilot():
    """The Grid Copilot: Translates Grid Chat/Chips into JSON and Executes with 2-Step Protected Action Override."""
    if request.method == 'OPTIONS': return '', 200
    data = request.json or {}
    filename = data.get('file')
    human_directive = data.get('directive')
    force_override = bool(data.get('force_override', False))
    precomputed_actions = data.get('planned_actions')

    if not filename or (not human_directive and not precomputed_actions):
        return jsonify({"error": "Missing parameters"}), 400

    safe_base = os.path.splitext(filename)[0].replace("full_cleaned_", "")
    clean_filename = filename.replace("full_cleaned_", "")

    processed_path = os.path.join(PROCESSED_DIR, f"full_cleaned_{clean_filename}")
    processed_csv = os.path.join(PROCESSED_DIR, f"full_cleaned_{safe_base}.csv")

    target_path = processed_path if os.path.exists(processed_path) else processed_csv
    if not os.path.exists(target_path):
        target_path = os.path.join(UPLOAD_DIR, filename)
        if not os.path.exists(target_path): return jsonify({"error": f"File {filename} not found"}), 404

    try:
        infer_match = re.search(r"Infer the missing or correct value for column '([^']+)' where internal _row_id is (\d+)", str(human_directive or ""))
        if infer_match and not precomputed_actions:
            infer_col = infer_match.group(1)
            infer_row_id = int(infer_match.group(2))
            ext = target_path.rsplit('.', 1)[1].lower() if '.' in target_path else ''
            if ext in ['csv', 'txt']: df_inf = pd.read_csv(target_path)
            elif ext in ['xlsx', 'xls']: df_inf = pd.read_excel(target_path)
            elif ext == 'parquet': df_inf = pd.read_parquet(target_path)
            elif ext in ['sqlite', 'db']:
                conn = sqlite3.connect(target_path)
                tables = pd.read_sql("SELECT name FROM sqlite_master WHERE type='table';", conn)
                df_inf = pd.read_sql(f"SELECT * FROM {tables['name'][0]}", conn)
                conn.close()
            else: df_inf = pd.read_csv(target_path)

            if infer_col in df_inf.columns and infer_row_id in df_inf.index:
                row_context = df_inf.loc[infer_row_id].to_dict()
                col_samples = df_inf[infer_col].dropna().unique()[:10].tolist()
                infer_prompt = (
                    f"You are repairing a single cell in dataset '{filename}'.\n"
                    f"Target Column: '{infer_col}'\n"
                    f"Current Row Data: {json.dumps(row_context, default=str)}\n"
                    f"Valid Examples from '{infer_col}': {json.dumps(col_samples, default=str)}\n\n"
                    f"Infer the clean, corrected value for '{infer_col}' in this specific row (for example, expanding abbreviations like 'Elec. Item 2' to 'Electronics Item 2', or inferring a missing category from the product name).\n"
                    f"Return ONLY valid JSON: {{\"inferred_value\": \"...\"}}"
                )
                raw_inf = swarm._execute_cascade([], infer_prompt, "Diagnostic Agent", require_json=True)
                parsed_inf = json.loads(raw_inf) if isinstance(raw_inf, str) else raw_inf
                inferred_val = parsed_inf.get("inferred_value")
                if inferred_val is not None:
                    create_backup(target_path)
                    if pd.api.types.is_numeric_dtype(df_inf[infer_col]):
                        try: inferred_val = pd.to_numeric(inferred_val)
                        except: pass
                    df_inf.at[infer_row_id, infer_col] = inferred_val
                    if ext in ['csv', 'txt', 'json', 'xml']: df_inf.to_csv(target_path, index=False)
                    elif ext in ['xlsx', 'xls']: df_inf.to_excel(target_path, index=False, engine='openpyxl')
                    elif ext == 'parquet': df_inf.to_parquet(target_path)
                    elif ext in ['sqlite', 'db']:
                        conn = sqlite3.connect(target_path)
                        df_inf.to_sql("cleaned_data", conn, if_exists="replace", index=False)
                        conn.close()
                    return jsonify({
                        "message": f"Inferred '{inferred_val}' for {infer_col} (Row {infer_row_id})",
                        "executed_actions": [{"action": "ai_cell_infer", "col": infer_col}]
                    }), 200

        # Reuse precomputed actions when user clicks 'Force Execute', otherwise translate via Master Orchestrator
        if force_override and precomputed_actions:
            new_actions = precomputed_actions
        else:
            schema = _get_fast_schema(target_path)
            new_actions = swarm.run_orchestrator_agent(filename, human_directive, schema=schema)

        recipe_dict = {"actions": new_actions}

        create_backup(target_path)
        engine = DeterministicEngine(output_dir=PROCESSED_DIR, workspace_dir=UPLOAD_DIR, audit_dir=AUDIT_DIR, swarm=swarm)

        max_retries = 2
        attempt = 0

        while attempt <= max_retries:
            final_file_path, audit_log, failed_steps = engine.apply_recipe(
                target_path, json.dumps(recipe_dict), human_override=force_override
            )

            if failed_steps:
                # Check if the failure was triggered by a Protected Guardrail Lock (Semantic Armor, dropna, or Statistical Drift)
                protected_locks = [
                    step for step in failed_steps
                    if any(tag in str(step.get("error", "")) for tag in ["Semantic Armor Lock", "Protected Action Lock", "Unsafe Operation", "Distribution Drift"])
                ]
                if protected_locks and not force_override:
                    lock_messages = [str(s.get("error", "")) for s in protected_locks]
                    return jsonify({
                        "requires_confirmation": True,
                        "warning": " | ".join(lock_messages),
                        "directive": human_directive,
                        "planned_actions": recipe_dict.get("actions", [])
                    }), 200

            if failed_steps and attempt < max_retries:
                print(f"[Copilot Healer] Orchestrator missed params or hallucinated. Auto-healing (Attempt {attempt+1})...")
                raw_healed = swarm.run_healer_agent(filename, recipe_dict, failed_steps)
                healed_recipe = safe_parse_recipe(raw_healed)
                if healed_recipe and isinstance(healed_recipe, dict):
                    if filename in healed_recipe and "actions" in healed_recipe[filename]:
                        recipe_dict["actions"] = healed_recipe[filename]["actions"]
                    elif "actions" in healed_recipe:
                        recipe_dict["actions"] = healed_recipe["actions"]
                attempt += 1
            elif failed_steps:
                return jsonify({
                    "error": "Engine failed to apply Copilot command.",
                    "failed_steps": failed_steps,
                    "planned_actions": recipe_dict.get("actions", [])
                }), 500
            else:
                break

        log_manual_audit(filename, {
            "action": "copilot_execution_override" if force_override else "copilot_execution",
            "column": "Multiple",
            "status": "Success",
            "details": f"AI Copilot executed (override={force_override}): '{human_directive}' via recipe: {json.dumps(recipe_dict)}",
            "timestamp": str(datetime.now())
        })

        return jsonify({
            "message": "Copilot command applied successfully!",
            "executed_actions": recipe_dict.get("actions", [])
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/editor-diagnosis', methods=['POST', 'OPTIONS'])
def editor_diagnosis():
    """The Expert Diagnostic Agent + Deterministic Gatekeeper Sieve."""
    if request.method == 'OPTIONS': return '', 200
    data = request.json or {}
    filename = data.get('file', 'Unknown')

    # 1. Safely Resolve Target File Path
    safe_base = os.path.splitext(filename)[0].replace("full_cleaned_", "")
    clean_filename = filename.replace("full_cleaned_", "")

    # --- CHECK BACKEND CACHE BEFORE RUNNING AI ---
    diag_cache_path = os.path.join(AUDIT_DIR, safe_base, "diagnostic_cache.json")
    if os.path.exists(diag_cache_path):
        try:
            with open(diag_cache_path, 'r', encoding='utf-8') as f:
                return jsonify(json.load(f)), 200
        except: pass

    processed_path = os.path.join(PROCESSED_DIR, f"full_cleaned_{clean_filename}")
    processed_csv = os.path.join(PROCESSED_DIR, f"full_cleaned_{safe_base}.csv")
    processed_db = os.path.join(PROCESSED_DIR, f"full_cleaned_{safe_base}.sqlite")

    target_path = None
    if os.path.exists(processed_path): target_path = processed_path
    elif os.path.exists(processed_csv): target_path = processed_csv
    elif os.path.exists(processed_db): target_path = processed_db
    else:
        staged_path = os.path.join(UPLOAD_DIR, filename)
        if os.path.exists(staged_path): target_path = staged_path

    if not target_path or not os.path.exists(target_path):
        return jsonify({"summary": "File not found for diagnosis.", "quick_fixes": []}), 404

    try:
        # 2. Robust File Loader
        ext = target_path.rsplit('.', 1)[1].lower() if '.' in target_path else ''
        if ext in ['csv', 'txt']: df = pd.read_csv(target_path)
        elif ext in ['xlsx', 'xls']: df = pd.read_excel(target_path)
        elif ext == 'parquet': df = pd.read_parquet(target_path)
        elif ext in ['sqlite', 'db']:
            conn = sqlite3.connect(target_path)
            tables = pd.read_sql("SELECT name FROM sqlite_master WHERE type='table';", conn)
            df = pd.read_sql(f"SELECT * FROM {tables['name'][0]}", conn) if not tables.empty else pd.DataFrame()
            conn.close()
        elif ext == 'json':
            with open(target_path, 'r') as f: df = pd.json_normalize(json.load(f))
        else: df = pd.read_csv(target_path)

        # Preserve string formatting on padded ZipCodes and Phones when reading CSVs
        for zcol in df.columns:
            z_low = str(zcol).lower()
            if any(k in z_low for k in ['zip', 'postal']) and pd.api.types.is_numeric_dtype(df[zcol]):
                df[zcol] = df[zcol].apply(lambda v: str(int(v)).zfill(5) if pd.notnull(v) else np.nan)
            elif any(k in z_low for k in ['phone', 'contact', 'tel']) and pd.api.types.is_numeric_dtype(df[zcol]):
                df[zcol] = df[zcol].apply(lambda v: str(int(v)) if pd.notnull(v) else np.nan)

        # 3. RUN UNIFIED DETERMINISTIC GATEKEEPER SIEVE
        leftovers, deterministic_fixes, xray, ugly_scores = run_gatekeeper_sieve(df)

        if not deterministic_fixes and not xray:
            clean_resp = {"summary": " The dataset is fully sanitized. No residual issues or structural anomalies detected by the Gatekeeper.", "quick_fixes": [], "dirt_regex": ""}
            os.makedirs(os.path.join(AUDIT_DIR, safe_base), exist_ok=True)
            try:
                with open(diag_cache_path, 'w', encoding='utf-8') as f:
                    json.dump(clean_resp, f, default=str)
            except: pass
            return jsonify(clean_resp), 200

        # 4. GRAB THE 3 UGLIEST ROWS & CONVERT TIMESTAMPS SAFELY
        ugly_indices = ugly_scores.nlargest(3).index
        ugly_df = df.loc[ugly_indices].copy()
        for c in ugly_df.columns:
            if pd.api.types.is_datetime64_any_dtype(ugly_df[c]):
                ugly_df[c] = ugly_df[c].astype(str).replace({'NaT': '', 'nan': ''})
        ugly_sample = json.loads(ugly_df.fillna("").to_json(orient='records', date_format='iso', default_handler=str))

        # 5. Fetch AI Summary while strictly using Deterministic Gatekeeper Chips so completed chips always disappear!
        try:
            raw_res = swarm.run_diagnostic_agent(filename, xray, ugly_sample, deterministic_fixes=deterministic_fixes)
            parsed_json = raw_res if isinstance(raw_res, dict) else json.loads(str(raw_res))
        except Exception as ai_err:
            print(f"[Diagnostic Agent Fallback] Using pure deterministic Gatekeeper output: {ai_err}")
            parsed_json = {
                "summary": " ".join(leftovers[:2]) if leftovers else "Residual anomalies detected by Gatekeeper.",
                "quick_fixes": deterministic_fixes[:4],
                "dirt_regex": ""
            }

        # Strictly bind quick_fixes to the Gatekeeper's remaining deterministic_fixes so fixed chips immediately vanish
        parsed_json["quick_fixes"] = deterministic_fixes[:4]

        # Map the safe tags back to actual RegEx or Math strings for the frontend
        if "dirt_regex" in parsed_json:
             tag = str(parsed_json["dirt_regex"]).strip().lower()
             if "[array]" in tag: parsed_json["dirt_regex"] = r'^\[.*\]$|^{.*}$'
             elif "[whitespace]" in tag: parsed_json["dirt_regex"] = r'^\s+|\s+$'
             elif "[corruption]" in tag: parsed_json["dirt_regex"] = '[\ufffd\x00-\x1f]'
             elif "[negative]" in tag: parsed_json["dirt_regex"] = "< 0"
             elif "[missing]" in tag: parsed_json["dirt_regex"] = "^$"
             else: parsed_json["dirt_regex"] = ""

        # --- SAVE TO BACKEND CACHE ---
        os.makedirs(os.path.join(AUDIT_DIR, safe_base), exist_ok=True)
        try:
            with open(diag_cache_path, 'w', encoding='utf-8') as f:
                json.dump(parsed_json, f, default=str)
        except: pass

        return jsonify(parsed_json), 200

    except Exception as e:
        print(f"[Diagnostic Agent Error] {e}")
        return jsonify({"summary": "Could not generate dynamic diagnosis due to a read error.", "quick_fixes": []}), 500

@app.route('/api/retry', methods=['POST'])
def retry_files():
    data = request.json or {}
    files_to_retry = data.get('files', [])

    # If no specific files are passed, grab ALL files currently marked as Failed or Unresolved
    if not files_to_retry:
        queue = TaskQueue(db_path=os.path.join(SYSTEM_WORKSPACE, "task_queue.db"))
        try:
            with queue._get_connection() as conn:
                cur = conn.execute("SELECT filename FROM task_queue WHERE status LIKE 'FAILED%' OR status='UNRESOLVED'")
                files_to_retry = [row[0] for row in cur.fetchall()]
        except Exception:
            pass

    if not files_to_retry:
        return jsonify({"error": "No failed files found to retry"}), 400

    try:
        queue = TaskQueue(db_path=os.path.join(SYSTEM_WORKSPACE, "task_queue.db"))
        with queue._get_connection() as conn:
            for filename in files_to_retry:
                conn.execute("UPDATE task_queue SET status='PENDING', retry_count=0 WHERE filename=?", (filename,))
            conn.commit()

        print(f"[Retry Engine] Resetting {len(files_to_retry)} failed files back to PENDING queue.")
        return clean_data()
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/clear-cache', methods=['POST'])
def clear_cache():
    try:
        import chromadb
        from chromadb.config import Settings

        db_path = os.path.join(SYSTEM_WORKSPACE, "chroma_db")

        # 1. Inject allow_reset directly into the client configuration
        client = chromadb.PersistentClient(
            path=db_path,
            settings=Settings(allow_reset=True)
        )

        # 2. Trigger the atomic hard-reset
        client.reset()

        print("[Vector Scout] ChromaDB internal hard-reset successful.")
        return jsonify({"status": "cleared", "message": "Vector cache wiped successfully!"}), 200

    except Exception as e:
        error_msg = str(e)
        print(f"[Vector Scout] Reset failed: {error_msg}")

        # Absolute fallback: attempt an OS-level wipe if the database is completely shattered
        import shutil
        db_path = os.path.join(SYSTEM_WORKSPACE, "chroma_db")
        try:
            if os.path.exists(db_path):
                shutil.rmtree(db_path, ignore_errors=True)
                return jsonify({"status": "force_cleared", "message": "Vector cache physically deleted!"}), 200
        except Exception:
            pass

        return jsonify({"error": error_msg}), 500

@app.route('/api/chat', methods=['POST', 'OPTIONS'])
def chat_with_swarm():
    if request.method == 'OPTIONS':
        return '', 200

    try:
        data = request.json
        user_message = data.get('message', '')

        # Support both single 'file' (legacy UI) and 'files' array (new UI)
        target_files = data.get('files', [])
        if data.get('file') and not target_files:
            target_files = [data.get('file')]

        if not target_files:
            return jsonify({"error": "No file(s) specified for analysis."}), 400

        dfs_dict = {}
        safe_bases = []

        # Load all requested datasets safely across ALL formats (.csv, .parquet, .sqlite, .xlsx)
        for fname in target_files:
            clean_fname = fname.replace("full_cleaned_", "")
            safe_base = os.path.splitext(clean_fname)[0]

            candidates = [
                os.path.join(PROCESSED_DIR, f"full_cleaned_{clean_fname}"),
                os.path.join(PROCESSED_DIR, f"full_cleaned_{safe_base}.csv"),
                os.path.join(PROCESSED_DIR, f"full_cleaned_{safe_base}.parquet"),
                os.path.join(PROCESSED_DIR, f"full_cleaned_{safe_base}.sqlite"),
                os.path.join(PROCESSED_DIR, f"full_cleaned_{safe_base}.xlsx"),
                os.path.join(PROCESSED_DIR, fname)
            ]
            target_p = next((p for p in candidates if os.path.exists(p)), None)
            if target_p:
                ext = target_p.rsplit('.', 1)[1].lower() if '.' in target_p else ''
                if ext in ['csv', 'txt']: df_loaded = pd.read_csv(target_p)
                elif ext == 'parquet': df_loaded = pd.read_parquet(target_p)
                elif ext in ['xlsx', 'xls']: df_loaded = pd.read_excel(target_p)
                elif ext in ['sqlite', 'db']:
                    conn = sqlite3.connect(target_p)
                    tables = pd.read_sql("SELECT name FROM sqlite_master WHERE type='table';", conn)
                    df_loaded = pd.read_sql(f"SELECT * FROM {tables['name'][0]}", conn) if not tables.empty else pd.DataFrame()
                    conn.close()
                else:
                    df_loaded = pd.read_csv(target_p)
                dfs_dict[fname] = df_loaded
                safe_bases.append(safe_base)

        if not dfs_dict:
            return jsonify({"error": "Sanitized files not found for analysis."}), 404

        # Run the multi-modal Analyst Agent with the dictionary of dataframes
        analyst = AnalysisAgent(swarm)
        analysis_payload = analyst.analyze(dfs_dict, user_message)

        # Silently log this query (including KPIs, Tables, and Chart Data) into ALL selected files' Audit trails for the Dossier
        for s_base in safe_bases:
            try:
                audit_path = os.path.join(AUDIT_DIR, f"audit_log_{s_base}.json")
                if not os.path.exists(audit_path):
                    with open(audit_path, 'w', encoding='utf-8') as f:
                        json.dump({"file": f"{s_base}.csv", "audit_trail": [], "analysis_queries": []}, f)
                with open(audit_path, 'r+', encoding='utf-8') as f:
                    audit_data = json.load(f)
                    if "analysis_queries" not in audit_data:
                        audit_data["analysis_queries"] = []
                    audit_data["analysis_queries"].append({
                        "query": user_message,
                        "datasets": target_files,
                        "kpis": analysis_payload.get("kpis", []),
                        "narrative": analysis_payload.get("narrative", ""),
                        "tables": analysis_payload.get("tables", ""),
                        "chart_data": analysis_payload.get("chart_data"),
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M")
                    })
                    f.seek(0)
                    json.dump(audit_data, f, indent=4)
                    f.truncate()
            except Exception as e:
                print(f"[Audit] Failed to log analysis query for {s_base}: {e}")

        return jsonify(analysis_payload), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/download/<path:filename>', methods=['GET'])
def download_file(filename):
    return send_from_directory(PROCESSED_DIR, filename, as_attachment=True)

@app.route('/api/quality-report', methods=['GET'])
def get_quality_report():
    filename = request.args.get('file')
    if not filename:
        return jsonify({"error": "Missing file parameter"}), 400

    safe_base = os.path.splitext(filename)[0].replace("full_cleaned_", "")
    report_content = "Quality report not generated for this file yet."

    try:
        report_path = os.path.join(AUDIT_DIR, safe_base, "quality_report.md")
        if os.path.exists(report_path):
            with open(report_path, 'r', encoding='utf-8', errors='ignore') as f:
                report_content = f.read()
    except Exception as e:
        report_content = f"Error loading report: {str(e)}"

    return jsonify({"report": report_content}), 200

@app.route('/api/download-report', methods=['GET'])
def download_report():
    filename = request.args.get('file')
    if not filename: return jsonify({"error": "Missing file"}), 400
    safe_base = os.path.splitext(filename)[0].replace("full_cleaned_", "")
    try:
        return send_from_directory(os.path.join(AUDIT_DIR, safe_base), "quality_report.md", as_attachment=True)
    except Exception as e:
        return jsonify({"error": "Report not found."}), 404

@app.route('/api/download-audit', methods=['GET'])
def download_audit():
    filename = request.args.get('file')
    if not filename: return jsonify({"error": "Missing file"}), 400
    safe_base = os.path.splitext(filename)[0]
    return send_from_directory(AUDIT_DIR, f"audit_log_{safe_base}.json", as_attachment=True)

@app.route('/api/forensic-summary', methods=['POST', 'OPTIONS'])
def forensic_summary():
    # Instantly approve the browser's CORS preflight check
    if request.method == 'OPTIONS':
        return '', 200

    data = request.json or {}
    filename = data.get('file', 'Unknown')
    audit_json = data.get('audit', '')
    report_md = data.get('report', '')

    try:
        # Check if we already saved a summary for this file version
        safe_base = os.path.splitext(filename)[0]
        audit_path = os.path.join(AUDIT_DIR, f"audit_log_{safe_base}.json")

        if os.path.exists(audit_path):
            with open(audit_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if "ai_summary" in data and data["ai_summary"]:
                    return jsonify({"summary": data["ai_summary"]}), 200

        # Ask the SwarmManager to generate it (Architecture Enforced)
        reply = swarm.generate_forensic_summary(filename, audit_json, report_md)

        # Save it back to the JSON file so we never generate it again
        if os.path.exists(audit_path):
            with open(audit_path, 'r+', encoding='utf-8') as f:
                data = json.load(f)
                data["ai_summary"] = reply
                f.seek(0)
                json.dump(data, f, indent=4)
                f.truncate()

        return jsonify({"summary": reply}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

def _markdown_to_html_blocks(md_text):
    """Converts Markdown narrative, pipe tables, and Mermaid flowcharts into publication-ready HTML."""
    if not md_text:
        return ""
    # Extract ```mermaid ... ``` blocks first and convert them into rendered Mermaid containers
    mermaid_blocks = {}
    def _save_mermaid(match):
        key = f"__MERMAID_BLOCK_{len(mermaid_blocks)}__"
        mermaid_blocks[key] = match.group(1).strip()
        return f"\n{key}\n"

    cleaned_md = re.sub(r'```mermaid\s*([\s\S]*?)```', _save_mermaid, str(md_text), flags=re.IGNORECASE)
    lines = cleaned_md.strip().splitlines()
    html_out = []
    in_table = False
    in_list = False

    def format_inline(txt):
        txt = re.sub(r'\*\*(.*?)\*\*', r'<strong>\1</strong>', txt)
        txt = re.sub(r'\*(.*?)\*', r'<em>\1</em>', txt)
        txt = re.sub(r'`(.*?)`', r'<code class="inline-code">\1</code>', txt)
        return txt

    for line in lines:
        s = line.strip()
        if not s:
            if in_table:
                html_out.append("</tbody></table></div>")
                in_table = False
            if in_list:
                html_out.append("</ul>")
                in_list = False
            continue

        if s in mermaid_blocks:
            if in_table: html_out.append("</tbody></table></div>"); in_table = False
            if in_list: html_out.append("</ul>"); in_list = False
            html_out.append(f'<div class="chart-card"><div class="chart-title">ARCHITECTURAL & RELATIONAL FLOWCHART</div><pre class="mermaid" style="display:flex;justify-content:center;background:#fff;padding:12px;">{mermaid_blocks[s]}</pre></div>')
            continue

        # Handle Markdown Pipe Tables
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(re.match(r'^[-:\s]+$', c) for c in cells if c):
                continue
            if not in_table:
                html_out.append('<div class="table-wrap"><table class="exec-table"><thead><tr>')
                for c in cells:
                    html_out.append(f"<th>{format_inline(c)}</th>")
                html_out.append("</tr></thead><tbody>")
                in_table = True
            else:
                html_out.append("<tr>")
                for c in cells:
                    html_out.append(f"<td>{format_inline(c)}</td>")
                html_out.append("</tr>")
            continue
        elif in_table:
            html_out.append("</tbody></table></div>")
            in_table = False

        # Handle Headings & Bullet Lists
        if s.startswith("### "):
            if in_list: html_out.append("</ul>"); in_list = False
            html_out.append(f'<h3 class="sec-h3">{format_inline(s[4:])}</h3>')
        elif s.startswith("#### "):
            if in_list: html_out.append("</ul>"); in_list = False
            html_out.append(f'<h4 class="sec-h4">{format_inline(s[5:])}</h4>')
        elif s.startswith("## "):
            if in_list: html_out.append("</ul>"); in_list = False
            html_out.append(f'<h3 class="sec-h3">{format_inline(s[3:])}</h3>')
        elif s.startswith(("- ", "* ")):
            if not in_list:
                html_out.append('<ul class="exec-list">')
                in_list = True
            html_out.append(f"<li>{format_inline(s[2:])}</li>")
        else:
            if in_list: html_out.append("</ul>"); in_list = False
            html_out.append(f'<p class="exec-p">{format_inline(s)}</p>')

    if in_table: html_out.append("</tbody></table></div>")
    if in_list: html_out.append("</ul>")
    return "\n".join(html_out)

def _render_single_svg(chart_data, width=720, height=290):
    """Renders a single full-color vector SVG chart supporting ALL 8 types with responsive compact scaling for 1/3 and 1/2 Bento cards."""
    if not isinstance(chart_data, dict) or not chart_data.get("data"):
        return ""
    rows = chart_data["data"][:15]
    if not rows:
        return ""
    c_type = str(chart_data.get("type", "bar")).lower()
    x_key = chart_data.get("xAxisKey") or list(rows[0].keys())[0]
    other_cols = [k for k in rows[0].keys() if k != x_key and not str(k).startswith("_")]
    y_key = chart_data.get("yAxisKey") if (chart_data.get("yAxisKey") in rows[0]) else (other_cols[0] if other_cols else list(rows[0].keys())[-1])
    title_str = chart_data.get("title") or f"{c_type.upper()} VISUALIZATION — {str(y_key).upper()} BY {str(x_key).upper()}"
    palette = ["#0284c7", "#059669", "#d97706", "#7c3aed", "#db2777", "#e11d48", "#2563eb", "#0d9488"]

    pts = []
    trend_pts = []
    for r in rows:
        lbl = str(r.get(x_key, ""))[:16]
        try:
            val = float(str(r.get(y_key, 0)).replace("$", "").replace(",", "").replace("%", "").strip())
        except Exception:
            val = 0.0
        try:
            t_val = float(r.get("_trendline", val))
        except Exception:
            t_val = val
        pts.append((lbl, val))
        trend_pts.append(t_val)

    max_v = max([abs(v) for _, v in pts] + [abs(t) for t in trend_pts] + [1.0])
    w, h = int(width), int(height)
    is_compact = w <= 500

    # 1. PIE / DONUT CHART (Responsive for both Full-Width and 1/3 or 1/2 Bento Cards)
    if c_type == "pie":
        total = sum(max(0.0, v) for _, v in pts) or 1.0
        cx = int(w * 0.27) if not is_compact else int(w * 0.28)
        cy = int(h * 0.52)
        radius = int(min(w * 0.21, h * 0.36))
        inner_r = int(radius * 0.48)
        leg_x = int(w * 0.54)
        start_angle = 0.0
        slices_svg, legend_svg = [], []
        max_slices = 6 if is_compact else 8
        for idx, (lbl, val) in enumerate(pts[:max_slices]):
            pct = max(0.0, val) / total
            angle = pct * 360.0
            color = palette[idx % len(palette)]
            end_angle = start_angle + angle
            r1, r2 = np.radians(start_angle - 90), np.radians(end_angle - 90)
            x1, y1 = cx + radius * np.cos(r1), cy + radius * np.sin(r1)
            x2, y2 = cx + radius * np.cos(r2), cy + radius * np.sin(r2)
            large_arc = 1 if angle > 180 else 0
            if pct >= 0.999:
                slices_svg.append(f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="{color}" />')
            elif pct > 0:
                slices_svg.append(f'<path d="M {cx} {cy} L {x1:.1f} {y1:.1f} A {radius} {radius} 0 {large_arc} 1 {x2:.1f} {y2:.1f} Z" fill="{color}" stroke="#ffffff" stroke-width="2"/>')
            ly = 28 + idx * (22 if is_compact else 25)
            f_sz = "10" if is_compact else "11"
            short_lbl = lbl[:12] if is_compact else lbl[:16]
            legend_svg.append(f'<rect x="{leg_x}" y="{ly}" width="11" height="11" rx="2" fill="{color}"/>')
            legend_svg.append(f'<text x="{leg_x + 16}" y="{ly + 9}" font-size="{f_sz}" fill="#1e293b" font-family="Inter, sans-serif"><tspan font-weight="700">{short_lbl}</tspan>: {val:,.1f} ({pct*100:.0f}%)</text>')
            start_angle = end_angle
        slices_svg.append(f'<circle cx="{cx}" cy="{cy}" r="{inner_r}" fill="#ffffff" />')
        return f'<div class="chart-card"><div class="chart-title">{title_str}</div><svg viewBox="0 0 {w} {h}" class="chart-svg">{"".join(slices_svg)}{"".join(legend_svg)}</svg></div>'

    # 2. RADAR (SPIDER) CHART (Responsive Padding so Labels Never Clip)
    if c_type == "radar":
        cx, cy = w / 2, h / 2 + 4
        radius = min(w, h) * (0.28 if is_compact else 0.33)
        n = len(pts)
        rings_svg, axes_svg, poly_coords, labels_svg = [], [], [], []
        for r_step in [0.25, 0.5, 0.75, 1.0]:
            ring_pts = []
            for idx in range(n):
                ang = np.radians((360.0 / max(1, n)) * idx - 90)
                rx, ry = cx + radius * r_step * np.cos(ang), cy + radius * r_step * np.sin(ang)
                ring_pts.append(f"{rx:.1f},{ry:.1f}")
            rings_svg.append(f'<polygon points="{" ".join(ring_pts)}" fill="none" stroke="#cbd5e1" stroke-dasharray="3 3"/>')
        for idx, (lbl, val) in enumerate(pts):
            ang = np.radians((360.0 / max(1, n)) * idx - 90)
            ax_x, ax_y = cx + radius * np.cos(ang), cy + radius * np.sin(ang)
            axes_svg.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{ax_x:.1f}" y2="{ax_y:.1f}" stroke="#e2e8f0"/>')
            norm_r = (max(0.0, val) / max_v) * radius
            px, py = cx + norm_r * np.cos(ang), cy + norm_r * np.sin(ang)
            poly_coords.append(f"{px:.1f},{py:.1f}")
            lx, ly = cx + (radius + 20) * np.cos(ang), cy + (radius + 14) * np.sin(ang)
            short_lbl = lbl[:10] if is_compact else lbl[:14]
            labels_svg.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="#0284c7" stroke="#fff" stroke-width="1.5"/>')
            labels_svg.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" font-size="9.5" font-weight="600" fill="#1e293b">{short_lbl} ({val:,.0f})</text>')
        poly_svg = f'<polygon points="{" ".join(poly_coords)}" fill="#0284c7" fill-opacity="0.25" stroke="#0284c7" stroke-width="2.2"/>'
        return f'<div class="chart-card"><div class="chart-title">{title_str}</div><svg viewBox="0 0 {w} {h}" class="chart-svg">{"".join(rings_svg)}{"".join(axes_svg)}{poly_svg}{"".join(labels_svg)}</svg></div>'

    # 3. TREEMAP HIERARCHY CHART
    if c_type == "treemap":
        total = sum(max(0.01, abs(v)) for _, v in pts) or 1.0
        cur_x, cur_y, rem_w, rem_h = 16.0, 16.0, w - 32.0, h - 32.0
        rects_svg = []
        horiz = True
        for idx, (lbl, val) in enumerate(pts[:10]):
            share = max(0.01, abs(val)) / total
            color = palette[idx % len(palette)]
            if idx == len(pts[:10]) - 1:
                bw, bh = rem_w, rem_h
            elif horiz:
                bw = max(42.0, rem_w * min(0.85, share * 1.4))
                bh = rem_h
                rem_w = max(18.0, rem_w - bw)
            else:
                bw = rem_w
                bh = max(32.0, rem_h * min(0.85, share * 1.4))
                rem_h = max(18.0, rem_h - bh)
            rects_svg.append(f'<rect x="{cur_x:.1f}" y="{cur_y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="4" fill="{color}" stroke="#ffffff" stroke-width="2"/>')
            rects_svg.append(f'<text x="{cur_x+8:.1f}" y="{cur_y+18:.1f}" font-size="10" font-weight="700" fill="#ffffff">{lbl[:12]}</text>')
            rects_svg.append(f'<text x="{cur_x+8:.1f}" y="{cur_y+32:.1f}" font-size="9.5" fill="#f8fafc">{val:,.1f}</text>')
            if horiz and idx < len(pts[:10]) - 1:
                cur_x += bw
            elif not horiz and idx < len(pts[:10]) - 1:
                cur_y += bh
            horiz = not horiz
        return f'<div class="chart-card"><div class="chart-title">{title_str}</div><svg viewBox="0 0 {w} {h}" class="chart-svg">{"".join(rects_svg)}</svg></div>'

    # 4. CARTESIAN CHARTS: BAR, COMPOSED, LINE, AREA, SCATTER
    pad_l, pad_r, pad_t, pad_b = (56, 20, 26, 56) if is_compact else (65, 28, 28, 60)
    plot_w, plot_h = w - pad_l - pad_r, h - pad_t - pad_b
    grid_svg = []
    for i in range(5):
        gy = pad_t + (plot_h * i / 4)
        g_val = max_v * (1 - i / 4)
        grid_svg.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{w-pad_r}" y2="{gy:.1f}" stroke="#e2e8f0" stroke-dasharray="4 4"/>')
        grid_svg.append(f'<text x="{pad_l-6}" y="{gy+3.5:.1f}" text-anchor="end" font-size="9.5" fill="#64748b" font-family="Inter, sans-serif">{g_val:,.0f}</text>')

    n = len(pts)
    marks_svg = []
    if c_type in ["line", "area", "scatter"]:
        coords = []
        for idx, (lbl, val) in enumerate(pts):
            px = pad_l + (idx * (plot_w / max(1, n - 1))) if n > 1 else pad_l + plot_w / 2
            py = pad_t + plot_h - (max(0.0, val) / max_v) * plot_h
            coords.append((px, py, lbl, val))
        if c_type == "area" and len(coords) > 1:
            poly_pts = " ".join([f"{px:.1f},{py:.1f}" for px, py, _, _ in coords])
            area_d = f"M {coords[0][0]:.1f},{pad_t+plot_h:.1f} L " + " L ".join([f"{px:.1f},{py:.1f}" for px, py, _, _ in coords]) + f" L {coords[-1][0]:.1f},{pad_t+plot_h:.1f} Z"
            marks_svg.append(f'<path d="{area_d}" fill="#7c3aed" fill-opacity="0.18"/>')
            marks_svg.append(f'<polyline fill="none" stroke="#7c3aed" stroke-width="2.8" points="{poly_pts}"/>')
        elif c_type == "line" and len(coords) > 1:
            poly_pts = " ".join([f"{px:.1f},{py:.1f}" for px, py, _, _ in coords])
            marks_svg.append(f'<polyline fill="none" stroke="#059669" stroke-width="2.8" points="{poly_pts}"/>')
        for idx, (px, py, lbl, val) in enumerate(coords):
            dot_col = "#d97706" if c_type == "scatter" else ("#7c3aed" if c_type == "area" else "#059669")
            marks_svg.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.5" fill="{dot_col}" stroke="#fff" stroke-width="1.5"/>')
            marks_svg.append(f'<text x="{px:.1f}" y="{py-8:.1f}" text-anchor="middle" font-size="9" font-weight="600" fill="#0f172a">{val:,.1f}</text>')
            marks_svg.append(f'<text x="{px:.1f}" y="{pad_t+plot_h+15:.1f}" text-anchor="end" transform="rotate(-22 {px:.1f} {pad_t+plot_h+15:.1f})" font-size="9.5" fill="#334155">{lbl[:13]}</text>')
    else:
        slot_w = plot_w / max(1, n)
        bar_w = min(44, slot_w * 0.64)
        trend_coords = []
        for idx, (lbl, val) in enumerate(pts):
            bh = (max(0.0, val) / max_v) * plot_h
            bx = pad_l + idx * slot_w + (slot_w - bar_w) / 2
            by = pad_t + plot_h - bh
            color = palette[idx % len(palette)]
            marks_svg.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{max(2.0, bh):.1f}" rx="4" fill="{color}"/>')
            marks_svg.append(f'<text x="{bx+bar_w/2:.1f}" y="{by-5:.1f}" text-anchor="middle" font-size="9" font-weight="600" fill="#0f172a">{val:,.1f}</text>')
            marks_svg.append(f'<text x="{bx+bar_w/2:.1f}" y="{pad_t+plot_h+15:.1f}" text-anchor="end" transform="rotate(-20 {bx+bar_w/2:.1f} {pad_t+plot_h+15:.1f})" font-size="9.5" fill="#334155">{lbl[:13]}</text>')
            t_y = pad_t + plot_h - (max(0.0, trend_pts[idx]) / max_v) * plot_h
            trend_coords.append(f"{bx+bar_w/2:.1f},{t_y:.1f}")
        if c_type == "composed" and len(trend_coords) > 1:
            marks_svg.append(f'<polyline fill="none" stroke="#d97706" stroke-width="2.5" stroke-dasharray="5 5" points="{" ".join(trend_coords)}"/>')

    return f'<div class="chart-card"><div class="chart-title">{title_str}</div><svg viewBox="0 0 {w} {h}" class="chart-svg">{"".join(grid_svg)}{"".join(marks_svg)}</svg></div>'

def _render_svg_chart(chart_data):
    """
    Renders either:
    - Multiple user-selected chart types (`selected_chart_types`),
    - A full 12-Column Multi-Chart Bento Grid (`'bento'` in selected_chart_types),
    - Or the active single chart type!
    """
    if not isinstance(chart_data, dict) or not chart_data.get("data"):
        return ""
    selected_types = chart_data.get("selected_chart_types") or [chart_data.get("type", "bar")]
    out_blocks = []

    def _span_to_width(span_val):
        if span_val <= 4: return 380
        if span_val <= 6: return 460
        if span_val <= 8: return 580
        return 740

    for st in selected_types:
        st_low = str(st).lower()
        if st_low == "bento":
            hero_span = int(chart_data.get("colSpan") or (7 if chart_data.get("sub_charts") else 12))
            hero_h = int(chart_data.get("cardHeight") or 280)
            primary_svg = f'<div style="grid-column: span {hero_span};">{_render_single_svg(chart_data, width=_span_to_width(hero_span), height=hero_h)}</div>'
            sub_svgs = []
            for sc in (chart_data.get("sub_charts") or []):
                sc_span = int(sc.get("colSpan") or 6)
                sc_h = int(sc.get("cardHeight") or 250)
                sub_svgs.append(f'<div style="grid-column: span {sc_span};">{_render_single_svg(sc, width=_span_to_width(sc_span), height=sc_h)}</div>')
            out_blocks.append(f'<div style="display:grid;grid-template-columns:repeat(12, 1fr);gap:14px;align-items:start;">{primary_svg}{"".join(sub_svgs)}</div>')
        else:
            clone = dict(chart_data)
            clone["type"] = st_low
            out_blocks.append(_render_single_svg(clone))

    return "\n".join(out_blocks)

@app.route('/api/export-analysis', methods=['GET', 'POST', 'OPTIONS'])
def export_executive_report():
    """Compiles selected (or all) analytical queries, multi-file tags, KPIs, tables, and full-color SVG charts into a publication-ready HTML/PDF Executive Report."""
    if request.method == 'OPTIONS':
        return '', 200

    req_json = request.get_json(silent=True) or {}
    filename = request.args.get('file') or req_json.get('file') or 'Workspace_Portfolio'
    selected_queries = req_json.get('queries')  # Optional curated array passed directly from React UI

    safe_base = os.path.splitext(filename)[0].replace("full_cleaned_", "")
    audit_path = os.path.join(AUDIT_DIR, f"audit_log_{safe_base}.json")

    try:
        audit_data = {}
        if os.path.exists(audit_path):
            with open(audit_path, 'r', encoding='utf-8') as f:
                audit_data = json.load(f)

        queries = selected_queries if (isinstance(selected_queries, list) and len(selected_queries) > 0) else audit_data.get("analysis_queries", [])
        if not queries:
            for af in os.listdir(AUDIT_DIR):
                if af.startswith("audit_log_") and af.endswith(".json"):
                    try:
                        with open(os.path.join(AUDIT_DIR, af), 'r', encoding='utf-8') as f2:
                            d2 = json.load(f2)
                            if d2.get("analysis_queries"):
                                queries = d2["analysis_queries"]
                                break
                    except Exception:
                        pass

        if not queries:
            return jsonify({"error": "No analysis queries selected or logged yet."}), 404

        # Collect all unique datasets covered in this report
        all_datasets = []
        for q in queries:
            for ds in (q.get("datasets") or [filename]):
                if ds not in all_datasets:
                    all_datasets.append(ds)

        sections_html = []
        for idx, q in enumerate(queries):
            ds_list = q.get("datasets") or [filename]
            ds_badges = "".join([f'<span class="ds-badge">📊 {d}</span>' for d in ds_list])

            # 1. KPI Cards HTML
            kpis = q.get("kpis") or []
            kpi_html = ""
            if kpis:
                cards = "".join([
                    f'<div class="kpi-card"><div class="kpi-label">{k.get("label", "Metric")}</div><div class="kpi-val">{k.get("value", "N/A")}</div></div>'
                    for k in kpis
                ])
                kpi_html = f'<div class="kpi-grid">{cards}</div>'

            # 2. Narrative & Table HTML
            narrative_html = _markdown_to_html_blocks(q.get("narrative", ""))
            table_html = _markdown_to_html_blocks(q.get("tables", "")) if q.get("tables") else ""

            # 3. Full-Color Vector SVG Chart
            chart_html = _render_svg_chart(q.get("chart_data"))

            sections_html.append(f'''
            <section class="report-section">
              <div class="sec-header">
                <div class="sec-num">SECTION 0{idx+1}</div>
                <h2 class="sec-title">{q.get("query", "Executive Analytical Inquiry")}</h2>
                <div class="ds-row"><strong>Source Dataset(s):</strong> {ds_badges}</div>
              </div>
              {kpi_html}
              <div class="narrative-box">{narrative_html}</div>
              {chart_html}
              {table_html}
            </section>
            ''')

        html_doc = f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Executive Business Intelligence Report — {", ".join(all_datasets)}</title>
  <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;700&display=swap');
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ font-family: 'Inter', -apple-system, sans-serif; background: #f1f5f9; color: #0f172a; line-height: 1.65; padding: 32px 16px; }}
    .toolbar {{ max-width: 960px; margin: 0 auto 20px auto; display: flex; justify-content: space-between; align-items: center; background: #0f172a; color: #fff; padding: 12px 20px; border-radius: 10px; box-shadow: 0 4px 15px rgba(0,0,0,0.15); }}
    .print-btn {{ background: #0284c7; color: #fff; border: none; padding: 8px 18px; border-radius: 6px; font-weight: 700; font-size: 13px; cursor: pointer; }}
    .print-btn:hover {{ background: #0369a1; }}
    .page {{ max-width: 960px; margin: 0 auto; background: #ffffff; padding: 56px 64px; border-radius: 14px; box-shadow: 0 10px 35px rgba(15,23,42,0.08); }}
    .report-cover {{ border-bottom: 3px solid #0f172a; padding-bottom: 28px; margin-bottom: 36px; display: flex; justify-content: space-between; align-items: flex-end; }}
    .tag {{ font-size: 11px; font-weight: 800; letter-spacing: 0.14em; color: #0284c7; text-transform: uppercase; margin-bottom: 8px; }}
    .main-title {{ font-size: 28px; font-weight: 800; color: #0f172a; letter-spacing: -0.02em; line-height: 1.2; }}
    .meta-box {{ text-align: right; font-size: 12px; color: #475569; }}
    .ds-badge {{ display: inline-block; background: #e0f2fe; color: #0369a1; font-family: 'JetBrains Mono', monospace; font-size: 11px; font-weight: 700; padding: 3px 10px; border-radius: 99px; margin-left: 6px; border: 1px solid #bae6fd; }}
    .report-section {{ margin-bottom: 32px; padding-bottom: 24px; border-bottom: 1px solid #e2e8f0; }}
    .sec-header {{ margin-bottom: 14px; page-break-after: avoid; break-after: avoid; }}
    .sec-num {{ font-size: 11px; font-weight: 800; color: #0284c7; letter-spacing: 0.12em; margin-bottom: 4px; }}
    .sec-title {{ font-size: 19px; font-weight: 800; color: #0f172a; margin-bottom: 6px; }}
    .ds-row {{ font-size: 12px; color: #475569; }}
    .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 12px; margin: 16px 0 20px 0; page-break-inside: avoid; break-inside: avoid; }}
    .kpi-card {{ background: #f8fafc; border: 1px solid #e2e8f0; border-left: 4px solid #0284c7; border-radius: 8px; padding: 12px 14px; }}
    .kpi-label {{ font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; color: #64748b; margin-bottom: 4px; }}
    .kpi-val {{ font-family: 'JetBrains Mono', monospace; font-size: 19px; font-weight: 800; color: #0f172a; }}
    .sec-h3 {{ font-size: 15px; font-weight: 700; color: #0f172a; margin: 14px 0 6px 0; page-break-after: avoid; break-after: avoid; }}
    .sec-h4 {{ font-size: 13px; font-weight: 700; color: #334155; text-transform: uppercase; margin: 12px 0 6px 0; page-break-after: avoid; break-after: avoid; }}
    .exec-p {{ font-size: 13.5px; color: #334155; margin-bottom: 8px; }}
    .exec-list {{ margin: 6px 0 12px 22px; font-size: 13.5px; color: #334155; }}
    .exec-list li {{ margin-bottom: 5px; }}
    .chart-card {{ margin: 18px 0; background: #ffffff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 16px 18px; box-shadow: 0 2px 6px rgba(0,0,0,0.03); page-break-inside: avoid; break-inside: avoid; }}
    .chart-title {{ font-size: 11px; font-weight: 800; letter-spacing: 0.1em; color: #475569; margin-bottom: 10px; border-bottom: 1px solid #f1f5f9; padding-bottom: 6px; }}
    .chart-svg {{ width: 100%; height: auto; display: block; }}
    .table-wrap {{ margin: 16px 0; overflow-x: auto; border: 1px solid #cbd5e1; border-radius: 8px; }}
    .exec-table {{ width: 100%; border-collapse: collapse; font-size: 12px; text-align: left; }}
    .exec-table thead {{ display: table-header-group; }}
    .exec-table tr {{ page-break-inside: avoid; break-inside: avoid; }}
    .exec-table th {{ background: #0f172a; color: #ffffff; font-weight: 700; text-transform: uppercase; font-size: 10.5px; letter-spacing: 0.05em; padding: 9px 12px; border-right: 1px solid #334155; }}
    .exec-table td {{ padding: 8px 12px; border-top: 1px solid #e2e8f0; border-right: 1px solid #e2e8f0; color: #1e293b; font-family: 'JetBrains Mono', monospace; font-size: 11.5px; }}
    .exec-table tr:nth-child(even) td {{ background: #f8fafc; }}
    @media print {{
      @page {{ margin: 12mm; }}
      body {{ background: #fff; padding: 0; }}
      .toolbar {{ display: none !important; }}
      .page {{ box-shadow: none; padding: 8px 12px; max-width: 100%; }}
      .report-cover {{ padding-bottom: 16px; margin-bottom: 20px; }}
    }}
  </style>
</head>
<body>
  <div class="toolbar">
    <span style="font-size:13px;font-weight:600;">📊 Executive Business Intelligence Dossier ({len(queries)} Curated Section{"" if len(queries)==1 else "s"})</span>
    <button class="print-btn" onclick="window.print()"> Save as PDF / Print Report</button>
  </div>
  <div class="page">
    <header class="report-cover">
      <div>
        <div class="tag">Executive Intelligence Dossier</div>
        <h1 class="main-title">Strategic Data Analysis &<br/>Quantitative Performance Report</h1>
        <div style="margin-top:12px;">{"".join([f'<span class="ds-badge" style="margin-left:0;margin-right:6px;">📁 {d}</span>' for d in all_datasets])}</div>
      </div>
      <div class="meta-box">
        <div><strong>Date Prepared:</strong> {datetime.now().strftime("%B %d, %Y")}</div>
        <div><strong>Included Inquiries:</strong> {len(queries)} Verified Section(s)</div>
        <div><strong>Data Hygiene Status:</strong> Sanitized (≥99% Validated)</div>
      </div>
    </header>
    {"".join(sections_html)}
  </div>
  <script type="module">
    import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.esm.min.mjs';
    mermaid.initialize({{ startOnLoad: true, theme: 'neutral' }});
  </script>
</body>
</html>'''

        os.makedirs(os.path.join(AUDIT_DIR, safe_base), exist_ok=True)
        report_filename = f"Executive_Report_{safe_base}.html"
        report_path = os.path.join(AUDIT_DIR, safe_base, report_filename)
        with open(report_path, 'w', encoding='utf-8') as f:
            f.write(html_doc)

        return send_from_directory(os.path.join(AUDIT_DIR, safe_base), report_filename, as_attachment=True)

    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/download-thoughts', methods=['GET'])
def download_thoughts():
    return send_from_directory(SYSTEM_WORKSPACE, "live_thoughts.json", as_attachment=True)

@app.route('/api/revert-to-raw', methods=['POST'])
def revert_to_raw():
    data = request.json or {}
    filename = data.get('file')
    if not filename: return jsonify({"error": "Missing file"}), 400

    clean_filename = filename.replace("full_cleaned_", "")
    safe_base = os.path.splitext(clean_filename)[0]

    # 1. Pull the true original file from the Forensic Audit Vault (always stored as _raw.csv)
    raw_archive = os.path.join(AUDIT_DIR, safe_base, f"{safe_base}_raw.csv")
    # Save as .csv in staging so the CSV archive never clashes with .sqlite/.parquet/.xlsx/.xml/.json readers
    restaged_filename = f"{safe_base}.csv"
    staging_path = os.path.join(UPLOAD_DIR, restaged_filename)

    if not os.path.exists(raw_archive):
        return jsonify({"error": "Original raw file not found in audit vault."}), 404

    try:
        import shutil
        # Remove any old extension variant in staging (e.g. .sqlite, .parquet, .xlsx, .sql, .xml, .json)
        for ext_var in ['.csv', '.xlsx', '.xls', '.json', '.parquet', '.sqlite', '.db', '.txt', '.xml', '.sql']:
            old_stg = os.path.join(UPLOAD_DIR, f"{safe_base}{ext_var}")
            if os.path.exists(old_stg) and old_stg != staging_path:
                try: os.remove(old_stg)
                except: pass

        shutil.copy2(raw_archive, staging_path)

        # 2. Delete all extension variants from task_queue DB so it acts like a fresh upload
        queue = TaskQueue(db_path=os.path.join(SYSTEM_WORKSPACE, "task_queue.db"))
        with queue._get_connection() as conn:
            conn.execute("DELETE FROM task_queue WHERE filename=? OR filename LIKE ?", (clean_filename, f"{safe_base}%"))
            conn.commit()

        # 3. Delete all processed versions across ALL 8 formats (.csv, .sqlite, .parquet, .xlsx, .xls) + .bak + cache
        for ext_var in ['', '.csv', '.sqlite', '.db', '.parquet', '.xlsx', '.xls', '.json', '.xml', '.txt']:
            target_proc = os.path.join(PROCESSED_DIR, f"full_cleaned_{safe_base}{ext_var}" if ext_var else f"full_cleaned_{clean_filename}")
            for p in [target_proc, f"{target_proc}.bak"]:
                if os.path.exists(p):
                    try: os.remove(p)
                    except: pass

        diag_cache = os.path.join(AUDIT_DIR, safe_base, "diagnostic_cache.json")
        if os.path.exists(diag_cache):
            try: os.remove(diag_cache)
            except: pass

        # 4. Wipe the semantic cache so the AI doesn't repeat its mistake
        if HAS_CHROMADB:
            import chromadb
            try:
                client = chromadb.PersistentClient(path=os.path.join(SYSTEM_WORKSPACE, "chroma_db"))
                col = client.get_collection("semantic_recipe_cache")
                col.delete(where={"filename": clean_filename})
                col.delete(where={"filename": restaged_filename})
            except: pass

        return jsonify({"message": f"Successfully reverted {restaged_filename} to Raw."}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)
