# =====================================================================
# --- GLOBAL TOOL REGISTRY (Single Source of Truth) ---
# =====================================================================
import re
GLOBAL_REGISTRY = {
    "structural": (
        f"1. STRUCTURAL & SHAPE:\n"
        f"   - 'drop_empty_rows' (no params)\n"
        f"   - 'drop_empty_cols' (no params)\n"
        f"   - 'drop_duplicates' (no params)\n"
        f"   - 'drop_rows_where_null' (requires 'col')\n"
        f"   - 'quarantine_nulls' (requires 'col')\n"
        f"   - 'drop_invalid' (requires 'col', 'condition' -> e.g. 'negative', 'probability', 'percentage', '< 0', '> 1')\n"
        f"   - 'quarantine_invalid' (requires 'col', 'condition' -> e.g. 'negative', 'probability', 'percentage', '< 0', '> 1')\n"
        f"   - 'rename_col' (requires 'col', 'new_name')\n"
        f"   - 'drop_col' (requires 'col')\n"
        f"   - 'set_header_row' (requires 'index')\n"
        f"   - 'melt' (requires 'id_vars', 'value_vars', 'var_name', 'value_name')\n"
        f"   - 'unpivot' (no params)\n"
        f"   - 'extract_subheader' (requires 'target_col', 'new_col_name')\n"
        f"   - 'flatten_nested_array' (requires 'col')\n"
        f"   - 'coalesce_columns' (requires 'target_col', 'fallback_col')\n"
    ),
    "casting": (
        f"2. CASTING & DATA TYPES:\n"
        f"   - 'clean_currency' (requires 'col')\n"
        f"   - 'extract_numeric' (requires 'col')\n"
        f"   - 'to_datetime' (requires 'col')\n"
        f"   - 'to_categorical' (requires 'col')\n"
        f"   - 'standardize_boolean' (requires 'col')\n"
        f"   - 'wipe_domain_violations' (requires 'col')\n"
        f"   - 'to_numeric' (requires 'col')\n"
    ),
    "formatting": (
        f"3. FORMATTING, STRING TEXT & MATH:\n"
        f"   - 'lower_case' (requires 'col')\n"
        f"   - 'upper_case' (requires 'col')\n"
        f"   - 'title_case' (requires 'col')\n"
        f"   - 'remove_special_chars' (requires 'col')\n"
        f"   - 'pad_strings' (requires 'col', 'width')\n"
        f"   - 'format_phone' (requires 'col')\n"
        f"   - 'format_email' (requires 'col')\n"
        f"   - 'repair_email_format' (requires 'col', 'fallback_domain')\n"
        f"   - 'replace_value' (requires 'col', 'old_val', 'new_val')\n"
        f"   - 'cross_column_math' (requires 'col', 'col2', 'operator', 'new_col_name')\n"
        f"   - 'anonymize_pii' (requires 'col')\n"
    ),
    "imputation": (
        f"4. IMPUTATION & MISSING DATA:\n"
        f"   - 'fill_null_zero' (requires 'col')\n"
        f"   - 'fill_null_value' (requires 'col', 'value' -> fills missing/null entries with a specific string or number like 'None' or 'Unknown')\n"
        f"   - 'fill_null_mean' (requires 'col')\n"
        f"   - 'fill_null_median' (requires 'col')\n"
        f"   - 'fill_null_cohort_median' (requires 'col', 'groupby_cols')\n"
        f"   - 'fill_null_cohort_mean' (requires 'col', 'groupby_cols')\n"
        f"   - 'fill_null_ffill' (requires 'col')\n"
        f"   - 'fill_null_bfill' (requires 'col')\n"
        f"   - 'flag_missing' (requires 'col')\n"
    ),
    "anomaly": (
        f"5. ANOMALY & OUTLIERS:\n"
        f"   - 'winsorize' (requires 'col')\n"
        f"   - 'drop_outliers_zscore' (requires 'col', 'threshold')\n"
        f"   - 'zscore_filter' (requires 'col', 'threshold')\n"
        f"   - 'quarantine_outliers' (requires 'col', 'threshold')\n"
        f"   - 'clip_iqr' (requires 'col')\n"
        f"   - 'flag_outliers' (requires 'col')\n"
    ),
    "fuzzy": (
        f"6. FUZZY & FEATURE TOOLS:\n"
        f"   - 'fuzzy_match' (requires 'col', 'target_value', 'threshold')\n"
        f"   - 'fuzzy_dedupe' (requires 'col', 'threshold')\n"
        f"   - 'canonicalize' (requires 'col', 'mapping')\n"
        f"   - 'semantic_cluster' (requires 'col')\n"
        f"   - 'derive_category_from_text' (requires 'col', 'source_col' -> fixes mismatched categories in 'col' by extracting/matching category keywords from 'source_col' such as 'prod_name')\n"
        f"   - 'ai_semantic_mapping' (requires 'col', 'context')\n"
        f"     * USE THIS for abbreviations (like 'NYSF') or highly fragmented categories that need an LLM to infer meaning based on the 'context'.\n"
    ),
    "geospatial": (
        f"7. GEOSPATIAL TOOLS:\n"
        f"   - 'geocode_address' (requires 'col')\n"
        f"   - 'validate_lat_lon' (requires 'lat_col', 'lon_col')\n"
        f"   - 'standardize_country_codes' (requires 'col')\n"
        f"   - 'standardize_zipcode' (requires 'col')\n"
    ),
    "join": (
        f"8. RELATIONAL TOOLS:\n"
        f"   - 'left_join' (requires 'target_file', 'left_on', 'right_on')\n"
        f"   - 'inner_join' (requires 'target_file', 'left_on', 'right_on')\n"
    ),
    "edge_cases": (
        f"9. DYNAMIC EDGE CASES (ESCAPE HATCH):\n"
        f"   - 'custom_pandas_script' (requires 'col', 'pandas_code', 'purpose')\n"
        f"     * USE THIS ONLY if no other tool fits the need (e.g., complex string parsing, conditional math, custom extraction).\n"
        f"     * 'pandas_code' MUST be a valid single-line Python string modifying 'df[col]' (e.g., \"df[col] = df[col].astype(str).str.split('@').str[-1]\").\n"
        f"     * 'purpose' MUST be a clear, 1-sentence plain-English explanation of what the script does and why (e.g., \"Extracts the email domain name after the '@' symbol in 'Email'.\")."
    )
}

# Auto-compile the full list for Orchestrator/Healer/Critic
GLOBAL_FULL_REGISTRY = "\n".join(GLOBAL_REGISTRY.values())

# Auto-extract just the names for the UI Diagnostic Editor
GLOBAL_TOOL_NAMES = ", ".join(re.findall(r"'(.*?)'", GLOBAL_FULL_REGISTRY))
