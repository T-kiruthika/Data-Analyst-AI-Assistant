# ============================================================
# FILE: .\core\validator.py
# ============================================================
import pandas as pd
import numpy as np
from scipy import stats
import unicodedata

class DataQualityValidator:
    """
    Generates a strict, brutally honest 0-100 Data Quality Score.
    Penalizes visual dirt, disguised nulls, mixed semantics, unnamed columns, and domain violations.
    Includes Fatal Tripwires to prevent silent passes on unflattened arrays.
    """
    def __init__(self):
        pass

    def calculate_completeness(self, df):
        """1. STRUCTURAL DIRT: Native Nulls and Disguised Nulls (Provenance-Aware)"""
        data_cols = [c for c in df.columns if not (str(c).endswith('_is_missing') or str(c).endswith('_is_imputed') or str(c).endswith('_is_outlier'))]
        if not data_cols or len(df) == 0: return 100.0

        total_cells = len(df) * len(data_cols)
        if total_cells == 0: return 100.0

        effective_missing = 0.0
        for col in data_cols:
            col_missing = int(df[col].isnull().sum())
            if df[col].dtype == 'object' or pd.api.types.is_string_dtype(df[col]):
                non_null_str = df[col].dropna().astype(str).str.strip().str.lower()
                disguised = non_null_str.isin(['', 'nan', 'null', 'n/a', 'na', 'none', '-', 'missing', 'tbd', 'unknown'])
                col_missing += int(disguised.sum())

            if col_missing > 0:
                # If missingness is explicitly tracked with provenance flags, penalize only 15% as much as raw untracked nulls
                has_provenance = (f"{col}_is_missing" in df.columns) or (f"{col}_is_imputed" in df.columns)
                effective_missing += (col_missing * 0.15) if has_provenance else float(col_missing)

        # Heavy penalty if an entire column was 100% wiped to NULL (e.g. device_type)
        wiped_cols = sum(1 for col in data_cols if df[col].dropna().empty)
        wiped_penalty = wiped_cols * 25.0

        return max(0.0, 100.0 - ((effective_missing / total_cells) * 100.0) - wiped_penalty)

    def calculate_uniqueness(self, df):
        """2. STRUCTURAL DIRT: Duplicate rows."""
        if len(df) == 0: return 100.0
        try:
            duplicate_rows = df.duplicated().sum()
        except TypeError:

            duplicate_rows = df.astype(str).duplicated().sum()
        return max(0.0, 100.0 - ((duplicate_rows / len(df)) * 100))

    def calculate_validity(self, df):
        """3. SEMANTIC & VISUAL DIRT: Dynamic anomaly detection and Fatal Tripwires."""
        if len(df) == 0: return 100.0
        violations = 0
        total_checks = 0
        fatal_penalty = 0.0

        # A. Header Integrity
        bad_cols = [c for c in df.columns if 'unnamed' in str(c).lower() or str(c).strip() == '']
        if bad_cols:
            violations += (len(bad_cols) * len(df))
            total_checks += (len(df.columns) * len(df))

        # Dynamic Evaluator Function (No Hardcoded Regex)
        def has_visual_dirt(s):
            if pd.isna(s): return False
            s_str = str(s)

            # 1. Structural stripping check
            if s_str != s_str.strip(): return True

            # 2. Universal Corruption Flag
            if '\ufffd' in s_str or 'CORRUPTED_BINARY_BLOB' in s_str: return True

            # 3. Dynamic Control Character Check
            for char in s_str:
                if unicodedata.category(char).startswith('C') and char not in ('\n', '\r', '\t'):
                    return True

            # 4. Trapped structural elements (JSON Arrays)
            if (s_str.startswith('<') and s_str.endswith('>')) or \
               (s_str.startswith('[') and s_str.endswith(']')) or \
               (s_str.startswith('{') and s_str.endswith('}')):
                return True

            return False

        # B. Visual Dirt & Mixed Types
        for col in df.columns:
            non_nulls = df[col].dropna()
            if len(non_nulls) == 0: continue

            total_checks += len(non_nulls)

            if df[col].dtype == 'object' or pd.api.types.is_string_dtype(df[col]):
                dirt_mask = non_nulls.apply(has_visual_dirt)
                dirt_count = dirt_mask.sum()
                violations += dirt_count

                # If more than 10% of a column is trapped in brackets/dirt, apply a massive penalty
                if dirt_count > 0 and (dirt_count / len(non_nulls)) > 0.10:
                    fatal_penalty = max(fatal_penalty, 20.0)

                # Mixed Semantics Detector
                try:
                    num_coerced = pd.to_numeric(non_nulls, errors='coerce')
                    num_count = num_coerced.notnull().sum()
                except:
                    num_count = 0

                text_count = len(non_nulls) - num_count
                if num_count > 0 and text_count > 0:
                    num_ratio = num_count / len(non_nulls)
                    if 0.05 < num_ratio < 0.95:
                        violations += min(num_count, text_count)

        # Symbol-Trapped Currency/Percent Detector ($117,000, $9615.36, 23%)
                s_str = non_nulls.astype(str).str.strip()
                sym_mask = s_str.str.contains(r'[$€£¥%]', regex=True, na=False)
                if sym_mask.any():
                    s_stripped = s_str.str.replace(r'[$€£¥%,\s]', '', regex=True)
                    if pd.to_numeric(s_stripped, errors='coerce').notna().mean() > 0.50:
                        violations += int(sym_mask.sum())

        # C. Numeric Domain & Probability Violations
        num_cols = df.select_dtypes(include=[np.number]).columns
        for col in num_cols:
            valid_data = df[col].dropna()
            if len(valid_data) > 0:
                total_checks += len(valid_data)
                median_val = valid_data.median()
                neg_count = int((valid_data < 0).sum())
                if median_val > 0 and neg_count > 0:
                    violations += neg_count
                if 0.0 <= median_val <= 1.0 and any(k in str(col).lower() for k in ['risk', 'prob', 'rate', 'margin']):
                    violations += int((valid_data > 1.0).sum())

        if total_checks == 0: return 100.0
        base_validity = max(0.0, 100.0 - ((violations / total_checks) * 100))

        # Apply the brutal penalty
        return max(0.0, base_validity - fatal_penalty)

    def calculate_contextual(self, df):
        """4. CONTEXTUAL DIRT: Outliers, Case Inconsistencies, Fragmentation."""
        if len(df) == 0: return 100.0
        violations = 0
        total_checks = 0

        # A. Statistical Outliers
        num_cols = df.select_dtypes(include=[np.number]).columns
        for col in num_cols:
            non_null = df[col].dropna()
            if len(non_null) > 3 and non_null.std() > 0:
                total_checks += len(non_null)
                z_scores = np.abs(stats.zscore(non_null))
                violations += (z_scores > 3.0).sum()

        # B. Visual Case Inconsistency & High Fragmentation
        text_cols = df.select_dtypes(include=['object', 'string']).columns
        for col in text_cols:
            non_null = df[col].dropna()
            if len(non_null) > 0:
                total_checks += len(non_null)

                try:
                    raw_nunique = non_null.nunique()
                except TypeError:
                    raw_nunique = non_null.astype(str).nunique()

                lower_nunique = non_null.astype(str).str.lower().nunique()
                if raw_nunique > lower_nunique:
                    violations += (raw_nunique - lower_nunique) * 2

                if 1 < raw_nunique < 150 and len(non_null) > 150:
                    unique_ratio = raw_nunique / len(non_null)
                    if unique_ratio < 0.2:
                        violations += int(len(non_null) * 0.05)

        if total_checks == 0: return 100.0
        return max(0.0, 100.0 - ((violations / total_checks) * 100))

    def calculate_retention(self, df_raw, df_clean, quarantined_count=0):
        """5. INTEGRITY GUARDRAIL: Punishes unjustified silent deletion while respecting quarantined rows."""
        if len(df_raw) == 0: return 100.0

        try:
            raw_dupes = int(df_raw.duplicated().sum())
        except TypeError:
            raw_dupes = int(df_raw.astype(str).duplicated().sum())

        try:
            empty_rows = int(df_raw.isnull().all(axis=1).sum())
        except Exception:
            empty_rows = 0

        expected_rows = len(df_raw) - raw_dupes - empty_rows
        if expected_rows <= 0: return 100.0

        # Account for rows safely isolated in the Quarantine Vault, capped at 20% of expected_rows
        # so mass-quarantining valid data (e.g. >20% of the table) is still penalized as data loss!
        max_forgiven_quarantine = int(expected_rows * 0.20)
        safe_quarantine = min(int(quarantined_count), max_forgiven_quarantine)
        accounted_rows = len(df_clean) + safe_quarantine
        retention_ratio = accounted_rows / expected_rows
        return max(0.0, min(100.0, retention_ratio * 100.0))

    def validate_dataset(self, df_raw, df_clean, quarantined_count=0):
        """Generates the formal report combining all 5 pillars with brutal strictness."""

        try: raw_missing = int(df_raw.isnull().sum().sum())
        except: raw_missing = 0

        try: raw_dupes = int(df_raw.duplicated().sum())
        except TypeError: raw_dupes = int(df_raw.astype(str).duplicated().sum())

        try: clean_missing = int(df_clean.isnull().sum().sum())
        except: clean_missing = 0

        try: clean_dupes = int(df_clean.duplicated().sum())
        except TypeError: clean_dupes = int(df_clean.astype(str).duplicated().sum())

        comp_score = self.calculate_completeness(df_clean)
        uniq_score = self.calculate_uniqueness(df_clean)
        val_score = self.calculate_validity(df_clean)
        cont_score = self.calculate_contextual(df_clean)
        ret_score = self.calculate_retention(df_raw, df_clean, quarantined_count=quarantined_count)

        # 5-Pillar Final Score
        final_score = (comp_score * 0.25) + (val_score * 0.25) + \
                      (cont_score * 0.15) + (uniq_score * 0.15) + \
                      (ret_score * 0.20)

        report = {
            "final_score": round(final_score, 2),
            "sub_scores": {
                "completeness": round(comp_score, 2),
                "validity": round(val_score, 2),
                "contextual": round(cont_score, 2),
                "uniqueness": round(uniq_score, 2),
                "retention": round(ret_score, 2)
            },
            "metrics": {
                "missing_values_before": raw_missing,
                "missing_values_after": clean_missing,
                "duplicate_rows_before": raw_dupes,
                "duplicate_rows_after": clean_dupes,
                "rows_retained_percentage": round(ret_score, 2)
            }
        }
        return report
