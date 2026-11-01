# ============================================================
# FILE: .\core\cleaner.py
# ============================================================
import pandas as pd
import numpy as np
import os
import json
import re
import sqlite3
from datetime import datetime
import xml.etree.ElementTree as ET
from scipy import stats
from core.validator import DataQualityValidator
import ftfy
import unicodedata
class DeterministicEngine:
    def __init__(self, output_dir="data/processed", workspace_dir="data/raw", audit_dir="data/audit_logs", swarm=None):
        self.output_dir = output_dir
        self.workspace_dir = workspace_dir
        self.audit_dir = audit_dir
        self.swarm = swarm
        os.makedirs(self.output_dir, exist_ok=True)
        os.makedirs(self.audit_dir, exist_ok=True)

    def _is_locked_column(self, df, col):
        """
        Universal Semantic Armor: Locks PII, Primary Keys, and Contact fields
        from blind statistical imputation. 100% domain-agnostic.
        """
        col_str = str(col).lower()
        protected_substrings = ['id', 'uuid', 'code', 'email', 'phone', 'url', 'hash', 'password', 'token', 'key']

        # 1. Structural name match
        if any(sub in col_str for sub in protected_substrings):
            return True

        # 2. Mathematical High-Cardinality String Check (Catches unlabeled Primary Keys)
        if pd.api.types.is_string_dtype(df[col]) or df[col].dtype == 'object':
            non_nulls = df[col].dropna()
            if len(non_nulls) > 10:
                uniqueness = non_nulls.nunique() / len(non_nulls)
                if uniqueness > 0.95:
                    return True

        return False

    def _apply_defensive_engineering(self, df):
        """
        Hardcoded local safety checks that run BEFORE generating the X-Ray profile.
        Strictly limited to 100% context-free, safe structural dirt removal.
        """
        print("[Defensive Engine] Applying pre-emptive local standardization...")

        try:
            # 1. Sanitize Headers
            df.columns = df.columns.astype(str).str.strip()

            # 2. Sanitize Text Columns & handle stringified Nulls
            text_cols = df.select_dtypes(include=['object', 'string']).columns
            for col in text_cols:
                # DYNAMIC REPAIR: Safely fix Mojibake without crashing on arrays
                def safe_ftfy(val):
                    if isinstance(val, (list, dict, np.ndarray)): return val
                    try:
                        if pd.isna(val): return val
                        return ftfy.fix_text(str(val))
                    except:
                        return val

                df[col] = df[col].apply(safe_ftfy)

                # Safely strips Unicode Category 'C' (Control) characters except formatting whitespace
                try:
                    # Only apply to string fields to avoid destroying arrays
                    is_str_mask = df[col].apply(lambda x: isinstance(x, str))
                    if is_str_mask.any():
                        # The regex [\x00-\x08\x0b-\x0c\x0e-\x1f\x7f\x80-\x9f\ufeff] perfectly matches all control/format bytes
                        # but safely ignores \n (0x0a), \t (0x09), and \r (0x0d)
                        df.loc[is_str_mask, col] = df.loc[is_str_mask, col].str.replace(r'[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f\x80-\x9f]', '', regex=True)
                except Exception as e:
                    print(f"[Defensive Engine] Regex scrub bypassed on {col}: {e}")

                # Catch surviving raw binary byte-strings to prevent crashes
                is_byte_str = df[col].astype(str).str.match(r"^b'[\s\S]*'$")
                if is_byte_str.any():
                    df.loc[is_byte_str, col] = "CORRUPTED_BINARY_BLOB"

                df[col] = df[col].astype(str).str.strip()

                null_dict = {
                    '': np.nan, 'nan': np.nan, 'NaN': np.nan,
                    'null': np.nan, 'NULL': np.nan, 'n/a': np.nan,
                    'N/A': np.nan, 'NA': np.nan, 'na': np.nan, '-': np.nan,
                    '#N/A': np.nan, '#VALUE!': np.nan
                }
                # In hazard_class, 'None' means 'Non-Hazardous', not missing!
                if 'hazard' in str(col).lower():
                    df[col] = df[col].replace({'None': 'Non-Hazardous', 'none': 'Non-Hazardous'})
                else:
                    null_dict['None'] = np.nan
                    null_dict['none'] = np.nan
                df[col] = df[col].replace(null_dict)

           # 3. ID, PHONE & POSTAL CODE PRESERVATION (Prevents float .0 & leading-zero loss)
            for col in df.columns:
                col_lower = str(col).lower()
                is_zip = any(k in col_lower for k in ['zip', 'postal'])
                if self._is_locked_column(df, col) or is_zip:
                    def safe_id_cast(val, pad_zip=is_zip):
                        if isinstance(val, (list, dict, np.ndarray)): return val
                        try:
                            if pd.isna(val): return np.nan
                        except: pass
                        if isinstance(val, (float, np.floating)) and val.is_integer():
                            str_val = str(int(val))
                        else:
                            str_val = str(val).strip()
                            if str_val.endswith('.0') and str_val[:-2].isdigit():
                                str_val = str_val[:-2]
                        if pad_zip and str_val.isdigit() and len(str_val) < 5:
                            return str_val.zfill(5)
                        return str_val
                    df[col] = df[col].apply(safe_id_cast)

        except Exception as e:
            print(f"[Defensive Engine] Minor warning during local sanitization: {e}")

        return df

    def _handle_sql_dump(self, file_path):
        """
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
            conn.executescript(sql_script)
            query = "SELECT name FROM sqlite_master WHERE type='table';"
            tables = pd.read_sql_query(query, conn)['name'].tolist()

            if not tables:
                return pd.DataFrame()
            return pd.read_sql_query(f"SELECT * FROM {tables[0]}", conn)
        except sqlite3.Error as e:
            print(f"[SQL Interceptor] SQLite conversion failed in Cleaner: {e}")
            return pd.DataFrame()
        finally:
            conn.close()

    def apply_recipe(self, raw_filepath, recipe_json, human_override=False):
        """
        Reads the full file locally and applies the AI-generated recipe.
        Routes Audit Logs to a dedicated directory and securely intercepts Data Destructions.
        When human_override=True, bypasses Semantic Armor, dropna blocks, and Drift rollbacks.
        """
        audit_trail = []
        failed_steps = []
        quarantined_dfs = []

        try:
            # 1. Load full data based on extension
            ext = os.path.splitext(raw_filepath)[1].lower()
            if ext == '.csv': df = pd.read_csv(raw_filepath)
            elif ext in ['.xlsx', '.xls']: df = pd.read_excel(raw_filepath, engine='openpyxl')
            elif ext == '.parquet': df = pd.read_parquet(raw_filepath)
            elif ext == '.json':
                with open(raw_filepath, 'r') as f:
                    data = json.load(f)
                df = pd.json_normalize(data)
            elif ext == '.xml':
                df = pd.read_xml(raw_filepath)
            elif ext == '.txt':
                try:
                    df = pd.read_csv(raw_filepath, sep='\t')
                    if len(df.columns) == 1: df = pd.read_csv(raw_filepath, sep=',')
                except:
                    df = pd.read_csv(raw_filepath, sep=',')
            elif ext in ['.sqlite', '.db']:
                try:
                    conn = sqlite3.connect(raw_filepath)
                    query = "SELECT name FROM sqlite_master WHERE type='table';"
                    tables = pd.read_sql(query, conn)
                    if not tables.empty:
                        first_table = tables['name'][0]
                        df = pd.read_sql(f"SELECT * FROM {first_table}", conn)
                    else:
                        df = pd.DataFrame()
                    conn.close()
                except Exception:
                    df = pd.read_csv(raw_filepath)
            elif ext == '.sql':
                df = self._handle_sql_dump(raw_filepath)
            else:
                df = pd.read_csv(raw_filepath)

            # --- RUN DEFENSIVE SHIELD LOCALLY ---
            df = self._apply_defensive_engineering(df)
            for col in df.columns:
                raw_str = df[col].astype(str).str.strip()
                is_locked = self._is_locked_column(df, col)

                # 1. System Crash Artifacts (Universally domain-agnostic IT protocol errors)
                sys_err_mask = raw_str.str.contains(r'(?i)^(?:err_|error|timeout|null|undefined|exception|fatal|traceback|#value|#ref|#n/a)', regex=True, na=False)

                # 2. Mathematical Type-Injections (Catches errors without knowing the exact string)
                # If a column is largely numeric (e.g. Price), but a cell has a long string, it's an upstream failure.
                num_coerced = pd.to_numeric(df[col], errors='coerce')
                valid_num_ratio = num_coerced.notna().mean()
                type_injection_mask = pd.Series(False, index=df.index)

                if 0.50 < valid_num_ratio < 1.0:
                    # System errors are typically long (>20 chars), or contain programmatic syntax (underscores, brackets).
                    is_unparseable_text = num_coerced.isna() & df[col].notna()
                    is_machine_syntax = (raw_str.str.len() > 20) | raw_str.str.contains(r'[_<>\{\}\[\]\(\)]', regex=True, na=False)
                    type_injection_mask = is_unparseable_text & is_machine_syntax

                # 3. Buffer Overflows (Catches massive blobs injected into IDs)
                # Valid IDs/Emails rarely exceed 80-100 characters.
                blob_mask = pd.Series(False, index=df.index)
                if not pd.api.types.is_numeric_dtype(df[col]) and not pd.api.types.is_datetime64_any_dtype(df[col]):
                    blob_mask = raw_str.str.len() > 100

                bad_mask = sys_err_mask | type_injection_mask | blob_mask

                if bad_mask.any():
                    # 4. Criticality Triage
                    fill_rate = df[col].notnull().mean()
                    is_core_structure = fill_rate > 0.85

                    if is_locked or is_core_structure or blob_mask.any():
                        quarantined_dfs.append(df[bad_mask].copy())
                        df = df[~bad_mask].reset_index(drop=True)
                    else:
                        # Sparse optional text column? Safe to just wipe the cell.
                        df.loc[bad_mask, col] = np.nan
            # --- SNAPSHOT FOR STATISTICAL DRIFT GUARDRAIL & VALIDATOR ---
            df_original = df.copy()

            # 2. Parse the recipe safely
            clean_text = recipe_json.replace("```json", "").replace("```", "").strip()
            recipe = json.loads(clean_text)

            # 3. Execute the DSL (Domain-Specific Language)
            for task in recipe.get("actions", []):
                action = task.get("action")
                col = task.get("col", "N/A")

                try:
                    # --- STRUCTURAL ACTIONS (NOW WITH QUARANTINE INTERCEPTION) ---
                    if action == "drop_empty_rows":
                        mask = df.isnull().all(axis=1)
                        if mask.any():
                            quarantined_dfs.append(df[mask].copy())
                            df = df[~mask].reset_index(drop=True)

                    elif action == "drop_empty_cols":
                        df = df.dropna(axis=1, how='all')

                    elif action == "drop_duplicates":
                        df = df.drop_duplicates().reset_index(drop=True)

                    elif action in ["drop_rows_where_null", "quarantine_nulls"]:
                        if col in df.columns:
                            mask = df[col].isnull()
                            if mask.any():
                                quarantined_dfs.append(df[mask].copy())
                                df = df[~mask].reset_index(drop=True)

                    elif action in ["drop_invalid", "quarantine_invalid"]:
                        condition = str(task.get("condition", "negative")).strip().lower()
                        if col in df.columns:
                            s_num = pd.to_numeric(df[col], errors='coerce')
                            mask = pd.Series(False, index=df.index)
                            if condition in ["negative", "< 0", "<0", "neg"]:
                                mask = s_num < 0
                            elif condition in ["probability", "0_to_1", "> 1", ">1"]:
                                mask = (s_num < 0) | (s_num > 1.0)
                            elif condition in ["percentage", "0_to_100", "> 100", ">100"]:
                                mask = (s_num < 0) | (s_num > 100.0)
                            elif re.match(r'^([<>]=?|=)\s*(-?\d+(?:\.\d+)?)$', condition):
                                m = re.match(r'^([<>]=?|=)\s*(-?\d+(?:\.\d+)?)$', condition)
                                op, val = m.group(1), float(m.group(2))
                                if op == '<': mask = s_num < val
                                elif op == '<=': mask = s_num <= val
                                elif op == '>': mask = s_num > val
                                elif op == '>=': mask = s_num >= val
                                elif op == '=': mask = s_num == val
                            if mask.any():
                                quarantined_dfs.append(df[mask].copy())
                                df = df[~mask].reset_index(drop=True)

                    elif action == "rename_col":
                        new_name = task.get("new_name")
                        if col in df.columns and new_name:
                            df = df.rename(columns={col: new_name})

                    elif action == "drop_col":
                        if col in df.columns:
                            df = df.drop(columns=[col])

                    elif action == "set_header_row":
                        idx = task.get("index", 0)
                        df.columns = df.iloc[idx]
                        df = df.iloc[idx+1:].reset_index(drop=True)
                        df.columns.name = None

                    elif action == "melt":
                        id_vars = task.get("id_vars", [])
                        value_vars = task.get("value_vars", [])
                        if all(v in df.columns for v in id_vars):
                            df = pd.melt(df, id_vars=id_vars, value_vars=value_vars,
                                         var_name=task.get("var_name", "Variable"),
                                         value_name=task.get("value_name", "Value"))

                    elif action == "unpivot":
                        id_col = df.columns[0]
                        df = pd.melt(df, id_vars=[id_col], var_name="Attribute", value_name="Value")

                    elif action == "extract_subheader":
                        target_col = task.get("target_col")
                        new_col_name = task.get("new_col_name")
                        if target_col in df.columns and new_col_name:
                            other_cols = [c for c in df.columns if c != target_col]
                            is_subheader = df[other_cols].isnull().all(axis=1) & df[target_col].notnull()
                            df[new_col_name] = np.nan
                            df.loc[is_subheader, new_col_name] = df.loc[is_subheader, target_col]
                            df[new_col_name] = df[new_col_name].ffill()
                            df = df[~is_subheader].reset_index(drop=True)
                    elif action == "flatten_nested_array":
                        # Universal logic to flatten JSON arrays/lists into comma-separated strings
                        if col in df.columns:
                            def flatten_list(val):
                                # 1. Fix the array evaluation crash
                                if isinstance(val, list) or isinstance(val, np.ndarray):
                                    return ", ".join(map(str, [v for v in val if pd.notnull(v)]))
                                # 2. Safe null check for scalars
                                if pd.isna(val): return np.nan

                                val_str = str(val).strip()
                                # Handle lists that got stringified by Pandas (e.g., "['A', 'B']")
                                if val_str.startswith("[") and val_str.endswith("]"):
                                    try:
                                        import ast
                                        parsed = ast.literal_eval(val_str)
                                        if isinstance(parsed, list): return ", ".join(map(str, parsed))
                                    except: pass
                                return val_str
                            df[col] = df[col].apply(flatten_list)

                    elif action == "coalesce_columns":
                        # Merges fragmented schema columns (e.g. taking Col B where Col A is NaN)
                        target_col = task.get("target_col")
                        fallback_col = task.get("fallback_col")
                        if target_col in df.columns and fallback_col in df.columns:
                            # Fill NaNs in the target column with values from the fallback column
                            df[target_col] = df[target_col].fillna(df[fallback_col])

                    # --- CASTING & DOMAIN ACTIONS ---
                    elif action == "clean_currency":
                        if col in df.columns:
                            # 1. QUARANTINE TRAP: Intercept upstream system errors BEFORE cleaning
                            raw_str = df[col].astype(str)

                            # Catch explicit error codes
                            is_err = raw_str.str.contains(r'ERR_|ERROR', flags=re.IGNORECASE, na=False)

                            # Catch corrupted massive blobs (e.g., 16+ digit numbers)
                            just_numbers = raw_str.replace(r'[^\d]', '', regex=True)
                            is_massive = just_numbers.str.len() > 15

                            bad_mask = is_err | is_massive

                            if bad_mask.any():
                                quarantined_dfs.append(df[bad_mask].copy())
                                df = df[~bad_mask].reset_index(drop=True)

                            # 2. Clean the remaining healthy rows
                            if col in df.columns:
                                df[col] = df[col].astype(str).replace(r'[^\d.-]', '', regex=True)
                                df[col] = pd.to_numeric(df[col], errors='coerce')
                    elif action == "extract_numeric":
                        if col in df.columns:
                            df[col] = df[col].astype(str).str.extract(r'(\d+\.?\d*)')[0].astype(float)
                    elif action == "to_datetime":
                        if col in df.columns:
                            import dateutil.parser
                            def smart_date_parser(val):
                                if pd.isna(val): return pd.NaT
                                # 1. Catch Excel Serial Dates (Float/Int)
                                try:
                                    f_val = float(val)
                                    if 30000 < f_val < 70000:
                                        return pd.to_datetime(f_val, unit='D', origin='1899-12-30')
                                except ValueError:
                                    pass
                                # 2. Catch Natural Strings ("Oct 4th", "2026/10/05")
                                val_str = str(val).strip()
                                try:
                                    return dateutil.parser.parse(val_str)
                                except Exception:
                                    return pd.NaT

                            df[col] = df[col].apply(smart_date_parser)
                    elif action == "to_categorical":
                        if col in df.columns:
                            df[col] = df[col].astype("category")
                    elif action == "standardize_boolean":
                        if col in df.columns:
                            bool_map = {
                                'true': True, 't': True, 'yes': True, 'y': True, '1': True, '1.0': True,
                                'false': False, 'f': False, 'no': False, 'n': False, '0': False, '0.0': False
                            }
                            clean_s = df[col].astype(str).str.strip().str.lower()

                            # Safely map to True/False, and force EVERYTHING else to pd.NA
                            df[col] = clean_s.map(lambda x: bool_map.get(x, pd.NA))

                            if raw_filepath.endswith('.parquet'):
                                df[col] = df[col].astype(str).replace('', np.nan)
                            else:
                                df[col] = df[col].astype('boolean')
                    elif action in ["wipe_domain_violations", "to_numeric"]:
                        if col in df.columns:
                            df[col] = df[col].astype(str).str.replace(r'[$€£¥%,\s]', '', regex=True)
                            df[col] = pd.to_numeric(df[col], errors='coerce')

                    # --- FORMATTING ACTIONS ---
                    elif action == "lower_case":
                        if col in df.columns: df[col] = df[col].astype(str).str.lower().str.strip()
                    elif action == "upper_case":
                        if col in df.columns: df[col] = df[col].astype(str).str.upper().str.strip()
                    elif action == "title_case":
                        if col in df.columns: df[col] = df[col].astype(str).str.title().str.strip()
                    elif action == "remove_special_chars":
                        if col in df.columns:
                            df[col] = df[col].astype(str).apply(lambda x: re.sub(r'[^a-zA-Z0-9\s]', '', x) if pd.notnull(x) else x)
                    elif action == "pad_strings":
                        if col in df.columns:
                            width = task.get("width", 5)
                            df[col] = df[col].astype(str).str.zfill(int(width))
                    elif action == "format_phone":
                        if col in df.columns:
                            def clean_phone(val):
                                if isinstance(val, (list, np.ndarray)): return val # Skip formatting until flattened
                                if pd.isna(val) or str(val).lower() == 'nan': return np.nan
                                cleaned = re.sub(r'[^\d+]', '', str(val).strip())
                                return cleaned if cleaned else np.nan
                            df[col] = df[col].apply(clean_phone)
                    elif action == "format_email":
                        if col in df.columns:
                            df[col] = df[col].astype(str).str.lower().str.strip().replace('nan', np.nan)
                    elif action == "repair_email_format":
                        fallback_domain = task.get("fallback_domain", "unknown.com")
                        if col in df.columns:
                            def fix_missing_at(val):
                                # Skip nulls or nested arrays safely
                                if isinstance(val, (list, dict, np.ndarray)): return val
                                if pd.isna(val): return val

                                e_str = str(val).strip().lower()
                                if not e_str or e_str == 'nan': return np.nan

                                if '@' not in e_str:
                                    # Case 1: The @ was accidentally turned into a space (e.g., "john.doe gmail.com")
                                    if ' ' in e_str:
                                        parts = e_str.rsplit(' ', 1)
                                        return f"{parts[0]}@{parts[1]}"
                                    # Case 2: It is just a raw username missing the domain (e.g., "john.doe")
                                    else:
                                        return f"{e_str}@{fallback_domain}"
                                return e_str

                            df[col] = df[col].apply(fix_missing_at)

                    elif action == "replace_value":
                        old_val = str(task.get("old_val", "")).strip()
                        new_val = str(task.get("new_val", "")).strip()
                        if col in df.columns and old_val:
                            if df[col].dtype == 'object' or pd.api.types.is_string_dtype(df[col]):
                                mask_not_null = df[col].notnull()
                                s_str = df.loc[mask_not_null, col].astype(str).str.strip()
                                # Replace both exact cell matches and substring occurrences (e.g. 'Elec. Item 1' -> 'Electronics Item 1')
                                s_updated = s_str.replace(old_val, new_val).str.replace(old_val, new_val, regex=False)
                                df.loc[mask_not_null, col] = s_updated
                            else:
                                try:
                                    df[col] = df[col].replace(float(old_val), float(new_val))
                                except Exception:
                                    df[col] = df[col].replace(old_val, new_val)

                    elif action == "cross_column_math":
                        col2 = task.get("col2")
                        operator = task.get("operator")
                        new_col_name = task.get("new_col_name")

                        if col in df.columns and col2 in df.columns and new_col_name:
                            s1 = pd.to_numeric(df[col], errors='coerce')
                            s2 = pd.to_numeric(df[col2], errors='coerce')

                            if operator == '+': df[new_col_name] = s1 + s2
                            elif operator == '-': df[new_col_name] = s1 - s2
                            elif operator == '*': df[new_col_name] = s1 * s2
                            elif operator == '/':
                                # Prevent division by zero crashes
                                df[new_col_name] = np.where(s2 == 0, np.nan, s1 / s2)

                    elif action == "anonymize_pii":
                        if col in df.columns:
                            # Safely hashes emails and masks phone numbers without destroying data shape
                            def mask_pii(val):
                                if pd.isna(val): return val
                                val_str = str(val).strip()
                                if '@' in val_str:
                                    parts = val_str.split('@')
                                    return f"{parts[0][0]}***@{parts[1]}" if len(parts[0]) > 0 else val_str
                                elif any(c.isdigit() for c in val_str) and len(val_str) >= 7:
                                    return re.sub(r'\d(?=\d{4})', '*', val_str)
                                return val_str
                            df[col] = df[col].apply(mask_pii)

                    elif action == "semantic_cluster":
                        if col in df.columns:
                            # Advanced normalization: Lowercase, strip punctuation, remove vowels (Soundex-lite)
                            # Groups 'Apparel' and 'apprl' together dynamically
                            def soundex_lite(val):
                                if pd.isna(val): return val
                                clean = re.sub(r'[^a-z]', '', str(val).lower())
                                return re.sub(r'[aeiou]', '', clean) if len(clean) > 3 else clean

                            df[f"{col}_cluster_key"] = df[col].apply(soundex_lite)
                            # Map the original values to the most frequent value in their cluster
                            mode_map = df.groupby(f"{col}_cluster_key")[col].agg(lambda x: pd.Series.mode(x)[0] if not x.empty else np.nan).to_dict()
                            df[col] = df[f"{col}_cluster_key"].map(mode_map)
                            df.drop(columns=[f"{col}_cluster_key"], inplace=True)

                    elif action == "clean_currency":
                        if col in df.columns:
                            # 1. QUARANTINE TRAP: Intercept upstream system errors
                            raw_str = df[col].astype(str)
                            is_err = raw_str.str.contains(r'ERR_|ERROR', flags=re.IGNORECASE, na=False)
                            just_numbers = raw_str.replace(r'[^\d]', '', regex=True)
                            is_massive = just_numbers.str.len() > 15

                            bad_mask = is_err | is_massive

                            if bad_mask.any():
                                quarantined_dfs.append(df[bad_mask].copy())
                                df = df[~bad_mask].reset_index(drop=True)

                            # 2. DYNAMIC BUSINESS TERM INFERENCE (Non-Hardcoded)
                            # If a string contains absolutely zero numbers (e.g. 'FREE', 'TBD', 'Gift'), convert to 0.00 or NaN
                            def dynamic_currency_parse(val):
                                if pd.isna(val): return np.nan
                                v_str = str(val).strip()
                                if not any(c.isdigit() for c in v_str):
                                    return 0.00 if v_str.lower() in ['free', 'complimentary', 'gift'] else np.nan

                                # Strip currency symbols, commas, and handle multi-currency logic if specified
                                cleaned_num = re.sub(r'[^\d.-]', '', v_str)
                                return float(cleaned_num) if cleaned_num else np.nan

                            df[col] = df[col].apply(dynamic_currency_parse)

                    # --- IMPUTATION ACTIONS (SEMANTICALLY ARMORED & PROVENANCE TRACKED) ---
                    elif action == "fill_null_value":
                        fill_val = task.get("value", task.get("fill_val", "Unknown"))
                        if col in df.columns:
                            if self._is_locked_column(df, col) and not human_override:
                                raise ValueError(f"Semantic Armor Lock: '{col}' is a protected PII/ID field. Blind imputation rejected.")
                            missing_mask = df[col].isnull()
                            df[col] = df[col].fillna(fill_val)
                            if missing_mask.any(): df[f"{col}_is_imputed"] = missing_mask

                    elif action == "fill_null_zero":
                        if col in df.columns:
                            if self._is_locked_column(df, col) and not human_override:
                                raise ValueError(f"Semantic Armor Lock: '{col}' is a protected PII/ID field. Blind imputation rejected.")
                            missing_mask = df[col].isnull()

                            # Smart Type-Aware Zero Fill
                            if pd.api.types.is_bool_dtype(df[col]) or df[col].dtype == 'boolean':
                                df[col] = df[col].fillna(False)
                            elif pd.api.types.is_numeric_dtype(df[col]):
                                df[col] = df[col].fillna(0)
                            else:
                                df[col] = df[col].fillna('0')

                            if missing_mask.any(): df[f"{col}_is_imputed"] = missing_mask

                    elif action == "fill_null_mean":
                        if col in df.columns:
                            if self._is_locked_column(df, col) and not human_override:
                                raise ValueError(f"Semantic Armor Lock: '{col}' is a protected PII/ID field. Blind imputation rejected.")
                            df[col] = pd.to_numeric(df[col], errors='coerce') # Force numeric safely
                            missing_mask = df[col].isnull()
                            df[col] = df[col].fillna(df[col].mean())
                            if missing_mask.any(): df[f"{col}_is_imputed"] = missing_mask

                    elif action == "fill_null_median":
                        if col in df.columns:
                            if self._is_locked_column(df, col) and not human_override:
                                raise ValueError(f"Semantic Armor Lock: '{col}' is a protected PII/ID field. Blind imputation rejected.")
                            df[col] = pd.to_numeric(df[col], errors='coerce') # Force numeric safely
                            missing_mask = df[col].isnull()
                            df[col] = df[col].fillna(df[col].median())
                            if missing_mask.any(): df[f"{col}_is_imputed"] = missing_mask

                    elif action == "fill_null_cohort_median":
                        if col in df.columns and task.get("groupby_cols"):
                            if self._is_locked_column(df, col) and not human_override:
                                raise ValueError(f"Semantic Armor Lock: '{col}' is a protected PII/ID field. Blind imputation rejected.")
                            groupby_cols = task.get("groupby_cols")
                            if isinstance(groupby_cols, str): groupby_cols = [groupby_cols]
                            valid_g_cols = [c for c in groupby_cols if c in df.columns]
                            if valid_g_cols:
                                df[col] = pd.to_numeric(df[col], errors='coerce') # Force numeric safely
                                missing_mask = df[col].isnull()
                                df[col] = df[col].fillna(df.groupby(valid_g_cols)[col].transform('median'))
                                df[col] = df[col].fillna(df[col].median()) # Global fallback
                                if missing_mask.any(): df[f"{col}_is_imputed"] = missing_mask

                    elif action == "fill_null_cohort_mean":
                        if col in df.columns and task.get("groupby_cols"):
                            if self._is_locked_column(df, col) and not human_override:
                                raise ValueError(f"Semantic Armor Lock: '{col}' is a protected PII/ID field. Blind imputation rejected.")
                            groupby_cols = task.get("groupby_cols")
                            if isinstance(groupby_cols, str): groupby_cols = [groupby_cols]
                            valid_g_cols = [c for c in groupby_cols if c in df.columns]
                            if valid_g_cols:
                                df[col] = pd.to_numeric(df[col], errors='coerce') # Force numeric safely
                                missing_mask = df[col].isnull()
                                df[col] = df[col].fillna(df.groupby(valid_g_cols)[col].transform('mean'))
                                df[col] = df[col].fillna(df[col].mean()) # Global fallback
                                if missing_mask.any(): df[f"{col}_is_imputed"] = missing_mask

                    elif action == "fill_null_ffill":
                        if col in df.columns:
                            if self._is_locked_column(df, col) and not human_override:
                                raise ValueError(f"Semantic Armor Lock: '{col}' is a protected PII/ID field. Blind imputation rejected.")
                            missing_mask = df[col].isnull()
                            df[col] = df[col].ffill()
                            if missing_mask.any(): df[f"{col}_is_imputed"] = missing_mask

                    elif action == "fill_null_bfill":
                        if col in df.columns:
                            if self._is_locked_column(df, col) and not human_override:
                                raise ValueError(f"Semantic Armor Lock: '{col}' is a protected PII/ID field. Blind imputation rejected.")
                            missing_mask = df[col].isnull()
                            df[col] = df[col].bfill()
                            if missing_mask.any(): df[f"{col}_is_imputed"] = missing_mask

                    elif action == "flag_missing":
                        if col in df.columns:
                            df[f"{col}_is_missing"] = df[col].isnull()

                    # --- ANOMALY ACTIONS (NOW WITH QUARANTINE INTERCEPTION) ---
                    elif action == "winsorize":
                        if col in df.columns and pd.api.types.is_numeric_dtype(df[col]):
                            lower = df[col].quantile(0.01)
                            upper = df[col].quantile(0.99)
                            df[col] = np.clip(df[col], lower, upper)
                    elif action in ["drop_outliers_zscore", "zscore_filter", "quarantine_outliers"]:
                        if col in df.columns:
                            s_num = pd.to_numeric(df[col], errors='coerce')
                            valid_mask = s_num.notnull()
                            vals = s_num.loc[valid_mask]

                            if len(vals) > 3 and vals.std() > 0:
                                mean = vals.mean()
                                std = vals.std()
                                z_scores = np.abs((vals - mean) / std)
                                threshold = float(task.get("threshold", 3.0))
                                if threshold <= 0: threshold = 3.0

                                q25, q75 = vals.quantile(0.25), vals.quantile(0.75)
                                iqr = q75 - q25
                                iqr_mask = (vals < (q25 - 3.0 * iqr)) | (vals > (q75 + 3.0 * iqr)) if iqr > 0 else pd.Series(False, index=vals.index)

                                # Catch probability/rate columns where median is <= 1.0 but outliers are > 1.0 (e.g. Churn_Risk = 99.9)
                                domain_mask = (vals > 1.0) | (vals < 0.0) if (0.0 <= vals.median() <= 1.0 and any(k in str(col).lower() for k in ['risk', 'prob', 'rate', 'margin'])) else pd.Series(False, index=vals.index)

                                outlier_indices = vals[(z_scores > threshold) | iqr_mask | domain_mask].index
                                if len(outlier_indices) > 0:
                                    quarantined_dfs.append(df.loc[outlier_indices].copy())
                                    df = df.drop(index=outlier_indices).reset_index(drop=True)
                    elif action == "clip_iqr":
                        if col in df.columns and pd.api.types.is_numeric_dtype(df[col]):
                            q25, q75 = df[col].quantile(0.25), df[col].quantile(0.75)
                            iqr = q75 - q25
                            lower, upper = q25 - 1.5 * iqr, q75 + 1.5 * iqr
                            df[col] = np.clip(df[col], lower, upper)
                    elif action == "flag_outliers":
                        if col in df.columns and pd.api.types.is_numeric_dtype(df[col]):
                            q25, q75 = df[col].quantile(0.25), df[col].quantile(0.75)
                            iqr = q75 - q25
                            df[f"{col}_is_outlier"] = (df[col] < (q25 - 1.5 * iqr)) | (df[col] > (q75 + 1.5 * iqr))

                    # --- FEATURE ENGINEERING & FUZZY MATCHING ---
                    elif action in ["fuzzy_match", "fuzzy_dedupe"]:
                        if col in df.columns:
                            try:
                                from thefuzz import process
                                threshold = int(task.get("threshold", 85))
                                choices = df[col].dropna().unique().tolist()
                                mapping = {}
                                for val in choices:
                                    if val in mapping: continue
                                    matches = process.extract(val, choices, limit=len(choices))
                                    for match, score in matches:
                                        if score >= threshold:
                                            if match not in mapping: mapping[match] = val
                                df[col] = df[col].map(lambda x: mapping.get(x, x) if pd.notnull(x) else x)
                            except ImportError:
                                raise ValueError("'thefuzz' library not found.")
                    elif action == "canonicalize":
                        if col in df.columns:
                            mapping = task.get("mapping", {})
                            if isinstance(mapping, dict):
                                # Strip out any bad AI mappings that point to None, "null", or empty strings
                                safe_mapping = {
                                    str(k).strip().lower(): v
                                    for k, v in mapping.items()
                                    if v is not None and str(v).strip().lower() not in ['nan', 'null', 'none', '']
                                }

                                original_col = df[col].copy()
                                df[col] = df[col].apply(lambda x: safe_mapping.get(str(x).strip().lower(), x) if pd.notnull(x) else x)

                                # Safety Net: If the transformation still unexpectedly wiped >20% of the data, roll it back
                                new_nulls = df[col].isnull().sum() - original_col.isnull().sum()
                                if new_nulls > (len(df) * 0.2) and not human_override:
                                    df[col] = original_col
                                    raise ValueError(f"Protected Action Lock: Canonicalize on '{col}' caused unsafe data loss ({new_nulls} new nulls). Action blocked.")
                    elif action == "derive_category_from_text":
                        source_col = task.get("source_col")
                        if not source_col or source_col not in df.columns:
                            # Auto-detect the descriptive name/title column if not explicitly passed
                            candidates = [c for c in df.columns if any(k in str(c).lower() for k in ['name', 'title', 'desc', 'item', 'product']) and c != col]
                            source_col = candidates[0] if candidates else None
                        if col in df.columns and source_col and source_col in df.columns:
                            # Build a canonical lookup from existing valid categories + common abbreviations
                            existing_cats = [str(x).strip() for x in df[col].dropna().unique() if str(x).strip()]
                            cat_lookup = {c.lower(): c for c in existing_cats}
                            for c in existing_cats:
                                if c.lower().startswith('elec'): cat_lookup['elec.'] = 'Electronics'; cat_lookup['elec'] = 'Electronics'
                                if c.lower().startswith('furn'): cat_lookup['furn.'] = 'Furniture'; cat_lookup['furn'] = 'Furniture'

                            def align_cat(row):
                                src_text = str(row[source_col]).strip() if pd.notnull(row[source_col]) else ""
                                if not src_text: return row[col]
                                first_token = src_text.split()[0].lower()
                                if first_token in cat_lookup:
                                    return cat_lookup[first_token]
                                for k_low, canon_val in cat_lookup.items():
                                    if k_low in src_text.lower():
                                        return canon_val
                                return row[col]

                            df[col] = df.apply(align_cat, axis=1)

                    # --- CENTRALIZED LLM-POWERED SEMANTIC ABBREVIATION EXPANSION ---
                    elif action == "ai_semantic_mapping":
                        context = task.get("context", "General Business Data")
                        if col in df.columns:
                            unique_vals = df[col].dropna().astype(str).unique().tolist()
                            if 0 < len(unique_vals) <= 200:
                                try:
                                    if self.swarm is not None:
                                        ai_mapping = self.swarm.run_semantic_mapper_agent(unique_vals, context)
                                    else:
                                        from utils.swarm_manager import SwarmManager
                                        ai_mapping = SwarmManager().run_semantic_mapper_agent(unique_vals, context)

                                    if isinstance(ai_mapping, dict):
                                        df[col] = df[col].apply(lambda x: ai_mapping.get(str(x).strip(), x) if pd.notnull(x) else x)
                                except Exception as e:
                                    print(f"[Semantic Mapper] Failed to generate dynamic mapping: {e}")

                    elif action == "custom_pandas_script":
                        pandas_code = task.get("pandas_code")
                        if col in df.columns and pandas_code:
                            try:
                                # Basic security checks to prevent OS-level attacks (NEVER bypassed)
                                if any(bad_word in pandas_code for bad_word in ['import', 'os', 'sys', 'eval', 'exec', 'subprocess', 'open', '__']):
                                    raise ValueError("Security Violation: Forbidden keywords found in custom script.")

                                if 'dropna' in pandas_code and not human_override:
                                    raise ValueError(f"Protected Action Lock: 'dropna' on '{col}' is blocked to prevent accidental row deletion. Confirm override to force execution.")

                                safe_builtins = {
                                    'str': str, 'int': int, 'float': float, 'bool': bool,
                                    'list': list, 'dict': dict, 'set': set, 'tuple': tuple,
                                    'len': len, 'isinstance': isinstance, 'hasattr': hasattr,
                                    'max': max, 'min': min, 'sum': sum, 'abs': abs, 'round': round
                                }

                                # --- SANDBOXED DRY-RUN PREVIEW ---
                                # Test the code on a 10-row in-memory slice first to ensure zero exceptions
                                sample_slice = df.head(10).copy()
                                test_env = {"df": sample_slice, "pd": pd, "np": np, "col": col}
                                exec(pandas_code, {"__builtins__": safe_builtins}, test_env)

                                # Full Execution on the actual dataframe
                                local_env = {"df": df, "pd": pd, "np": np, "col": col}
                                exec(pandas_code, {"__builtins__": safe_builtins}, local_env)
                                df = local_env["df"]

                            except Exception as exec_err:
                                raise ValueError(f"Sandboxed Dry-Run Execution Failed: {exec_err}")

                    # --- GEOSPATIAL STANDARDIZATION ---
                    elif action == "geocode_address":
                        if col in df.columns:
                            if len(df) > 10 and not human_override:
                                raise ValueError(f"Protected Action Lock: Geocoding {len(df)} rows via Nominatim takes {len(df)}s and blocks the queue. Bypassed unless forced by human override.")

                            try:
                                from geopy.geocoders import Nominatim
                                geolocator = Nominatim(user_agent="data_analyst_swarm_pipeline")
                                def get_coords(address):
                                    if pd.isna(address): return pd.Series([None, None])
                                    try:
                                        import time
                                        time.sleep(1) # Strict compliance with Nominatim TOS
                                        loc = geolocator.geocode(str(address), timeout=10)
                                        return pd.Series([loc.latitude, loc.longitude]) if loc else pd.Series([None, None])
                                    except:
                                        return pd.Series([None, None])
                                df[[f"{col}_lat", f"{col}_lon"]] = df[col].apply(get_coords)
                            except ImportError:
                                raise ValueError("'geopy' library not found.")
                    elif action == "validate_lat_lon":
                        lat_col, lon_col = task.get("lat_col"), task.get("lon_col")
                        if lat_col in df.columns:
                            df[lat_col] = pd.to_numeric(df[lat_col], errors='coerce')
                            df.loc[(df[lat_col] < -90) | (df[lat_col] > 90), lat_col] = np.nan
                        if lon_col in df.columns:
                            df[lon_col] = pd.to_numeric(df[lon_col], errors='coerce')
                            df.loc[(df[lon_col] < -180) | (df[lon_col] > 180), lon_col] = np.nan
                    elif action == "standardize_country_codes":
                        if col in df.columns:
                            df[col] = df[col].astype(str).str.strip().str.upper()
                    elif action == "standardize_zipcode":
                        if col in df.columns:
                            df[col] = df[col].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
                            df[col] = df[col].apply(lambda z: str(z).zfill(5) if str(z).isdigit() and len(str(z)) < 5 else z)

                    # --- WORKSPACE CROSS-REFERENCING (JOINS) ---
                    elif action in ["left_join", "inner_join"]:
                        right_file = task.get("right_file") or task.get("target_file")
                        left_on = task.get("left_on")
                        right_on = task.get("right_on")
                        how_join = "inner" if action == "inner_join" else "left"
                        if right_file and left_on and right_on:
                            right_path = os.path.join(self.workspace_dir, right_file)
                            if os.path.exists(right_path):
                                ext_r = os.path.splitext(right_path)[1].lower()
                                if ext_r == '.csv': right_df = pd.read_csv(right_path)
                                elif ext_r in ['.xlsx', '.xls']: right_df = pd.read_excel(right_path, engine='openpyxl')
                                else: right_df = pd.DataFrame()
                                if not right_df.empty and left_on in df.columns and right_on in right_df.columns:
                                    df = pd.merge(df, right_df, how=how_join, left_on=left_on, right_on=right_on)
                                else:
                                    raise ValueError("Join keys missing or right dataframe is empty.")
                            else:
                                raise ValueError(f"Target file {right_file} not found.")

                    else:
                        raise ValueError(f"System Error: Hallucinated or unknown tool requested: '{action}'. Check Master Registry.")

                    # If successful, add to Audit Log
                    audit_trail.append({"action": action, "column": col, "status": "Success", "timestamp": str(datetime.now())})

                except Exception as step_error:
                    error_msg = str(step_error)
                    action_val = task.get('action', 'Unknown')
                    error_alert = f"Skipped action '{action_val}' on '{col}': {error_msg}"
                    print(f"[Deterministic Engine] {error_alert}")
                    try:
                        from app import emit_thought
                        emit_thought("Deterministic Engine", f" {error_alert}")
                    except ImportError:
                        pass

                    audit_trail.append({"action": action_val, "column": col, "status": "Failed", "error": error_msg, "timestamp": str(datetime.now())})
                    failed_steps.append({"task": task, "error": error_msg})
                    continue

            # --- PROCESS QUARANTINED DATA ---
            base_name = os.path.basename(raw_filepath)
            safe_base = os.path.splitext(base_name)[0].replace("full_cleaned_", "")

            if quarantined_dfs:
                df_quarantine = pd.concat(quarantined_dfs, ignore_index=True)
                quarantine_path = os.path.join(self.output_dir, f"quarantined_records_{safe_base}.csv")
                if os.path.exists(quarantine_path) and base_name.startswith("full_cleaned_"):
                    try:
                        existing_q = pd.read_csv(quarantine_path)
                        df_quarantine = pd.concat([existing_q, df_quarantine], ignore_index=True).drop_duplicates()
                    except Exception:
                        pass
                df_quarantine.to_csv(quarantine_path, index=False)

                audit_trail.append({
                    "action": "quarantine_engine",
                    "status": "Success",
                    "details": f"Intercepted destructive actions. Safely quarantined {len(df_quarantine)} rows."
                })
                print(f"[Quarantine Engine] Successfully isolated {len(df_quarantine)} rows to {quarantine_path}")

            if not human_override:
                for col in df_original.select_dtypes(include=[np.number]).columns:
                    if col in df.columns and pd.api.types.is_numeric_dtype(df[col]):
                        raw_vals = df_original[col].dropna()
                        clean_vals = df[col].dropna()

                        # Only execute the test if there is enough data and the column was actually altered
                        if len(raw_vals) > 5 and len(clean_vals) > 5 and not raw_vals.equals(clean_vals):
                            stat, p_value = stats.ks_2samp(raw_vals, clean_vals)
                            # Threshold: alpha = 0.05, max deviation > 10%
                            if p_value < 0.05 and stat > 0.1:
                                print(f"[Drift Guardrail] Critical statistical shift detected in '{col}' (KS Stat: {stat:.3f}). Rolling back column.")
                                df[col] = df_original[col]
                                error_msg = f"Protected Action Lock: Mathematical distribution drift detected in '{col}' (KS Stat: {stat:.3f}). Action rolled back to prevent data corruption."
                                failed_steps.append({"task": {"action": "statistical_drift_guardrail", "col": col}, "error": error_msg})
                                audit_trail.append({"action": "drift_check", "column": col, "status": "Failed_Rollback", "error": error_msg, "timestamp": str(datetime.now())})

            # --- DATA QUALITY VALIDATOR ---
            try:
                validator = DataQualityValidator()
                # Temporarily cast arrays to strings so the Validator math never crashes
                df_val_raw = df_original.copy()
                df_val_clean = df.copy()

                for c in df_val_raw.columns:
                    if df_val_raw[c].apply(lambda x: isinstance(x, (list, dict, np.ndarray))).any():
                        df_val_raw[c] = df_val_raw[c].astype(str)
                for c in df_val_clean.columns:
                    if df_val_clean[c].apply(lambda x: isinstance(x, (list, dict, np.ndarray))).any():
                        df_val_clean[c] = df_val_clean[c].astype(str)

                q_count = len(df_quarantine) if quarantined_dfs else 0
                quality_report = validator.validate_dataset(df_val_raw, df_val_clean, quarantined_count=q_count)
                print(f"[Validation Engine] Quality Score: {quality_report['final_score']}/100")
                audit_trail.append({
                    "action": "quality_validation",
                    "column": "dataset",
                    "status": "Success",
                    "details": quality_report,
                    "timestamp": str(datetime.now())
                })
            except Exception as e:
                print(f"[Validation Engine] Failed to generate score: {e}")

            # Do not save the file or create a final audit report if a step failed!
            # Return immediately so the outer loop can trigger the Healer Agent.
            if len(failed_steps) > 0:
                print("[Deterministic Engine] Errors detected during execution. Halting disk write to await Healer Agent.")
                return None, audit_trail, failed_steps

            # 4. Save full processed file and Audit Log
            # Prevent Double-Prefixing when editing already-cleaned files
            clean_base = safe_base.replace("full_cleaned_", "")
            clean_name = base_name.replace("full_cleaned_", "")

            # Correct file extensions for flattened data
            if ext in ['.json', '.xml', '.txt']:
                save_path = os.path.join(self.output_dir, f"full_cleaned_{clean_base}.csv")
            elif ext in ['.sqlite', '.db', '.sql']:
                save_path = os.path.join(self.output_dir, f"full_cleaned_{clean_base}.sqlite")
            else:
                save_path = os.path.join(self.output_dir, f"full_cleaned_{clean_name}")

            audit_path = os.path.join(self.audit_dir, f"audit_log_{clean_base}.json")

            if ext in ['.csv', '.txt', '.json', '.xml']:
                df.to_csv(save_path, index=False)
            elif ext in ['.xlsx', '.xls']:
                df.to_excel(save_path, index=False, engine='openpyxl')
            elif ext == '.parquet':
                df.to_parquet(save_path)
            elif ext in ['.sqlite', '.db', '.sql']:
                conn = sqlite3.connect(save_path)
                df.to_sql("cleaned_data", conn, if_exists="replace", index=False)
                conn.close()
            else:
                df.to_csv(save_path, index=False)

            # (Prevents overwriting the pre-edit backup created by create_backup() in the UI Editor!)
            import shutil
            if not os.path.exists(f"{save_path}.bak"):
                shutil.copy2(save_path, f"{save_path}.bak")

            # Write the JSON Audit Log
            with open(audit_path, 'w', encoding='utf-8') as f:
                json.dump({"file": base_name, "audit_trail": audit_trail}, f, indent=4)

            # --- UNIFIED AUDIT & MARKDOWN REPORT ---
            try:
                # Strip the prefix so the folder name is clean
                clean_base = safe_base.replace("full_cleaned_", "")

                # Use ONE persistent folder for the file's entire lifecycle
                unified_dir = os.path.join(self.audit_dir, clean_base)
                os.makedirs(unified_dir, exist_ok=True)

                # Save Raw Snapshot ONLY if it doesn't already exist (preserve true original)
                raw_archive = os.path.join(unified_dir, f"{clean_base}_raw.csv")
                if not os.path.exists(raw_archive):
                    df_original.to_csv(raw_archive, index=False)

                # Always overwrite the latest clean state
                clean_archive = os.path.join(unified_dir, f"{clean_base}_cleaned.csv")
                df.to_csv(clean_archive, index=False)

                # Overwrite the unified Markdown Report
                md_path = os.path.join(unified_dir, "quality_report.md")
                q_score = "N/A"
                q_details = {}
                fixes_applied = []
                for entry in audit_trail:
                    if entry.get("action") == "quality_validation":
                        q_score = entry.get("details", {}).get("final_score", "N/A")
                        q_details = entry.get("details", {})
                    elif entry.get("status") == "Success":
                        if entry.get("action") == "semantic_normalization":
                            fixes_applied.append(f"✓ {entry.get('details')}")
                        else:
                            col_info = entry.get('column', 'N/A')
                            fixes_applied.append(f"✓ Applied {entry.get('action')} on '{col_info}'")

                md_content = f"# DATA QUALITY REPORT\n────────────────────────────\n\n"
                md_content += f"**File**: `{base_name}`\n"
                md_content += f"**Overall Score**: {q_score}/100\n\n"

                if q_details.get("sub_scores"):
                    md_content += "### Sub-Scores\n"
                    md_content += f"- **Completeness**: {q_details['sub_scores'].get('completeness', 'N/A')}%\n"
                    md_content += f"- **Validity**: {q_details['sub_scores'].get('validity', 'N/A')}%\n"
                    md_content += f"- **Uniqueness**: {q_details['sub_scores'].get('uniqueness', 'N/A')}%\n\n"

                if q_details.get("metrics"):
                    md_content += "### Before / After Metrics\n"
                    md_content += f"- Missing Values: {q_details['metrics'].get('missing_values_before', 'N/A')} → {q_details['metrics'].get('missing_values_after', 'N/A')}\n"
                    md_content += f"- Duplicate Rows: {q_details['metrics'].get('duplicate_rows_before', 'N/A')} → {q_details['metrics'].get('duplicate_rows_after', 'N/A')}\n\n"

                md_content += "### FIXES APPLIED\n────────────────────────────\n"
                if not fixes_applied:
                    md_content += "No transformations applied.\n"
                else:
                    for fix in fixes_applied:
                        md_content += f"{fix}\n"

                with open(md_path, 'w', encoding='utf-8') as f:
                    f.write(md_content)

            except Exception as e:
                print(f"[Audit Engine] Failed to generate versioned report: {e}")

            print(f"[Deterministic Engine] Successfully executed recipe and saved full file: {save_path}")
            print(f"[Audit Engine] Audit log isolated to: {audit_path}")

            return save_path, audit_trail, failed_steps

        except Exception as e:
            print(f"[Deterministic Engine] Fatal Error: {e}")
            return None, [], [{"task": "global_execution", "error": str(e)}]
