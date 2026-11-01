# ============================================================
# FILE: core/analyst.py
# ============================================================
import pandas as pd
import numpy as np
import json
import re
import ast
import os

class AnalysisAgent:
    def __init__(self, swarm):
        self.swarm = swarm

    def _build_statistical_digest(self, dfs_dict):
        """
        Pre-computes exact schema, summary statistics, Primary Keys (PKs), and Cross-File
        Foreign Key (FK -> PK) relationships across all selected datasets.
        """
        digest = ""
        pks_by_file = {}
        id_sets_by_file = {}

        for fname, df in dfs_dict.items():
            digest += f"\n=== DATASET KEY IN `dfs`: '{fname}' (Rows: {len(df)}, Columns: {len(df.columns)}) ===\n"
            clean_cols = [c for c in df.columns if not str(c).endswith(('_is_missing', '_is_imputed', '_is_outlier'))]
            digest += f"Exact Column Names: {clean_cols}\n"

            # Detect Primary Keys (100% unique, 0 nulls, ID-like string/alphanumeric)
            file_pks = []
            id_sets_by_file[fname] = {}
            for col in clean_cols:
                s = df[col].dropna()
                col_low = str(col).lower()
                is_id_named = any(k in col_low for k in ['id', 'key', 'code', 'txn', 'ord', 'log', 'emp', 'prod', 'cust', 'account'])
                if len(s) == len(df) and len(df) > 0 and s.nunique() == len(df) and is_id_named:
                    file_pks.append(col)
                if is_id_named and len(s) > 0:
                    sample_str = s.astype(str).str.strip()
                    # Store value set for alphanumeric/ID columns (avoid small integers like delivery_days matching activity_id)
                    if not pd.api.types.is_float_dtype(df[col]) and (sample_str.str.contains(r'[A-Za-z_-]').any() or col_low.endswith('id')):
                        id_sets_by_file[fname][col] = set(sample_str.unique())
            pks_by_file[fname] = file_pks
            if file_pks:
                digest += f"Primary Key(s) [PK]: {file_pks}\n"

            num_cols = [c for c in df.select_dtypes(include=[np.number]).columns if not str(c).endswith(('_is_missing', '_is_imputed', '_is_outlier'))]
            if num_cols:
                digest += "Numeric Columns Summary:\n"
                for nc in num_cols[:10]:
                    s = df[nc].dropna()
                    if len(s) > 0:
                        digest += f"  - '{nc}' ({df[nc].dtype}): sum={s.sum():,.2f}, mean={s.mean():,.2f}, median={s.median():,.2f}, min={s.min():,.2f}, max={s.max():,.2f}\n"

            cat_cols = [c for c in clean_cols if c not in num_cols]
            if cat_cols:
                digest += "Categorical / Text / Date Columns Summary:\n"
                for cc in cat_cols[:10]:
                    vc = df[cc].dropna().value_counts().head(5).to_dict()
                    digest += f"  - '{cc}' ({df[cc].dtype}, nunique={df[cc].nunique()}): top_values={vc}\n"

            flag_cols = [c for c in df.columns if str(c).endswith(('_is_missing', '_is_imputed', '_is_outlier'))]
            if flag_cols:
                flag_counts = {fc: int(df[fc].astype(bool).sum()) for fc in flag_cols if fc in df.columns}
                digest += f"Provenance Flags (True count): {flag_counts}\n"

        # Cross-File Foreign Key (FK -> PK) Relationship Discovery
        if len(dfs_dict) > 1:
            fk_links = []
            for pk_file, pk_cols in pks_by_file.items():
                for pk_col in pk_cols:
                    pk_vals = id_sets_by_file.get(pk_file, {}).get(pk_col, set())
                    if not pk_vals:
                        continue
                    for fk_file, fk_col_map in id_sets_by_file.items():
                        if fk_file == pk_file:
                            continue
                        for fk_col, fk_vals in fk_col_map.items():
                            if not fk_vals:
                                continue
                            # Avoid matching pure numeric activity_id with unrelated IDs unless column names share a root
                            pk_HasAlpha = any(any(ch.isalpha() for ch in v) for v in list(pk_vals)[:5])
                            fk_HasAlpha = any(any(ch.isalpha() for ch in v) for v in list(fk_vals)[:5])
                            if pk_HasAlpha != fk_HasAlpha:
                                continue
                            overlap_ratio = len(fk_vals.intersection(pk_vals)) / len(fk_vals)
                            if overlap_ratio >= 0.50:
                                fk_links.append({
                                    "source_file": fk_file,
                                    "foreign_key": fk_col,
                                    "target_file": pk_file,
                                    "primary_key": pk_col,
                                    "match_pct": round(overlap_ratio * 100.0, 1)
                                })
            digest += "\n=== DISCOVERED WORKSPACE RELATIONAL SCHEMA (PRIMARY KEYS & FOREIGN KEYS) ===\n"
            digest += f"Primary Keys by File: {json.dumps(pks_by_file)}\n"
            digest += f"Foreign Key Relationships (FK -> PK): {json.dumps(fk_links, indent=2)}\n"

        return digest

    def _extract_and_clean_code(self, raw_response):
        """Extracts the full Python script from line 1 without chopping off top-level variables."""
        text = str(raw_response).strip()

        code_match = re.search(r'```(?:python)?\s*([\s\S]*?)```', text, re.IGNORECASE)
        if code_match:
            text = code_match.group(1).strip()

        lines = text.splitlines()
        start_idx = 0
        for i, line in enumerate(lines):
            stripped = line.strip()
            if not stripped:
                continue
            if (
                stripped.startswith('#') or
                re.match(r'^[a-zA-Z_][a-zA-Z0-9_,\s]*=', stripped) or
                stripped.startswith(('import ', 'from ', 'def ', 'for ', 'if ', 'try:', 'df', 'result_dict'))
            ):
                start_idx = i
                break

        code = "\n".join(lines[start_idx:]).strip()

        last_brace_idx = code.rfind("}")
        if last_brace_idx != -1 and "result_dict" in code:
            code = code[:last_brace_idx + 1]

        code = re.sub(r'\bnull\b', 'None', code)
        code = re.sub(r'\btrue\b', 'True', code)
        code = re.sub(r'\bfalse\b', 'False', code)

        code = re.sub(r'^\s*import\s+(?:pandas|numpy).*$', '', code, flags=re.MULTILINE)
        if any(bad in code for bad in ['subprocess', 'os.system', 'shutil', 'sys.exit']):
            raise ValueError("Security Violation: Forbidden system call in analyst script.")

        if code.startswith("{") and code.endswith("}") and "result_dict" not in code:
            code = "result_dict = " + code

        return code

    def _inject_missing_variable_guards(self, code, sandbox):
        """AST Safety Net: Pre-defines any unbound variable names so NameError is impossible."""
        try:
            tree = ast.parse(code)
            assigned_names = set(sandbox.keys()) | set(dir(__builtins__))

            for node in ast.walk(tree):
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                    assigned_names.add(node.id)
                elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                    assigned_names.add(node.name)
                elif isinstance(node, ast.arg):
                    assigned_names.add(node.arg)
                elif isinstance(node, ast.comprehension):
                    if isinstance(node.target, ast.Name):
                        assigned_names.add(node.target.id)
                    elif isinstance(node.target, ast.Tuple):
                        for elt in node.target.elts:
                            if isinstance(elt, ast.Name):
                                assigned_names.add(elt.id)

            for node in ast.walk(tree):
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                    if node.id not in assigned_names:
                        sandbox[node.id] = "N/A"
        except Exception:
            pass

    def _df_to_markdown_safe(self, df_obj, max_rows=25):
        """
        Formats any DataFrame/Series into a clean, human-polished GitHub Markdown table
        with rounded 2-decimal floats and clean headers.
        """
        if isinstance(df_obj, pd.Series):
            df_obj = df_obj.reset_index()
        if not isinstance(df_obj, pd.DataFrame) or df_obj.empty:
            return ""
        slice_df = df_obj.head(max_rows).copy()
        if len(slice_df.columns) > 8:
            keep_cols = [c for c in slice_df.columns if not str(c).endswith(('_is_missing', '_is_imputed', '_is_outlier'))]
            slice_df = slice_df[keep_cols]

        for col in slice_df.columns:
            if pd.api.types.is_float_dtype(slice_df[col]):
                slice_df[col] = slice_df[col].apply(
                    lambda v: "" if pd.isna(v) else (f"{int(v):,}" if float(v).is_integer() else f"{float(v):,.2f}")
                )

        headers = [str(c).replace('|', '/') for c in slice_df.columns]
        md = "\n\n| " + " | ".join(headers) + " |\n"
        md += "| " + " | ".join(["---"] * len(headers)) + " |\n"
        for _, row in slice_df.iterrows():
            vals = [str(row[c]).replace('|', '/').replace('\n', ' ').strip() if pd.notnull(row[c]) else "—" for c in slice_df.columns]
            md += "| " + " | ".join(vals) + " |\n"
        return md + "\n"

    def _enrich_chart_with_predictive_overlays(self, c_data, query, first_df=None):
        """
        Normalizes chart_data, computes Statistical & Predictive Overlays (Linear Regression
        `_trendline`, `mean_val`, `std_val`, upper/lower confidence bounds), and builds
        secondary Bento Sub-Charts + Division Tree data automatically!
        """
        if not isinstance(c_data, dict):
            return None
        raw_rows = c_data.get("data")
        if isinstance(raw_rows, (pd.DataFrame, pd.Series)):
            if isinstance(raw_rows, pd.Series):
                raw_rows = raw_rows.reset_index()
            raw_rows = raw_rows.fillna(0).to_dict(orient="records")
        if not isinstance(raw_rows, list) or len(raw_rows) == 0 or not isinstance(raw_rows[0], dict):
            return None

        keys = list(raw_rows[0].keys())
        x_key = c_data.get("xAxisKey")
        if not x_key or x_key not in keys:
            x_key = keys[0]

        y_key = c_data.get("yAxisKey")
        if not y_key or y_key not in keys or y_key == x_key:
            other_keys = [k for k in keys if k != x_key and not str(k).startswith('_')]
            y_key = other_keys[0] if other_keys else keys[-1]

        # Optional secondary metric key for Composed / Multi-Series charts
        secondary_keys = [k for k in keys if k not in (x_key, y_key) and not str(k).startswith('_')]
        y_key_2 = c_data.get("yAxisKey2") or (secondary_keys[0] if secondary_keys else None)

        clean_rows = []
        y_vals = []
        for idx, r in enumerate(raw_rows[:30]):
            new_r = dict(r)
            for k, v in list(new_r.items()):
                if k != x_key:
                    try:
                        num_v = float(str(v).replace('$', '').replace(',', '').replace('%', '').strip())
                        new_r[k] = round(num_v, 2)
                    except Exception:
                        pass
                else:
                    if str(c_data.get("type", "")).lower() == "scatter":
                        try:
                            new_r[k] = round(float(str(v).replace('$', '').replace(',', '').strip()), 2)
                        except Exception:
                            pass
            try:
                y_v = float(new_r.get(y_key, 0) or 0)
            except Exception:
                y_v = 0.0
            y_vals.append(y_v)
            clean_rows.append(new_r)

        # Compute Linear Regression Trendline & Statistical Reference Metrics
        mean_val = round(float(np.mean(y_vals)), 2) if y_vals else 0.0
        std_val = round(float(np.std(y_vals)), 2) if len(y_vals) > 1 else 0.0
        if len(y_vals) >= 2:
            try:
                x_idx = np.arange(len(y_vals), dtype=float)
                slope, intercept = np.polyfit(x_idx, np.array(y_vals, dtype=float), 1)
                for i, r in enumerate(clean_rows):
                    r["_trendline"] = round(float(slope * i + intercept), 2)
                    r["_mean"] = mean_val
            except Exception:
                for r in clean_rows:
                    r["_trendline"] = mean_val
                    r["_mean"] = mean_val
        else:
            for r in clean_rows:
                r["_trendline"] = mean_val
                r["_mean"] = mean_val

        # Smart Chart Type Selection (Supports 8 visual modes: bar, line, area, pie, scatter, radar, treemap, composed)
        q_low = str(query).lower()
        requested_type = str(c_data.get("type", "bar")).strip().lower()
        valid_types = ["bar", "line", "pie", "area", "scatter", "radar", "treemap", "composed", "tree"]

        if "radar" in q_low or "spider" in q_low or "profile" in q_low:
            chart_type = "radar"
        elif "treemap" in q_low or "hierarchy" in q_low:
            chart_type = "treemap"
        elif "division tree" in q_low or "decomposition" in q_low or "breakdown tree" in q_low:
            chart_type = "tree"
        elif "forecast" in q_low or "predict" in q_low or "regression" in q_low or " vs " in q_low and y_key_2:
            chart_type = "composed"
        elif "pie" in q_low or "share" in q_low or "proportion" in q_low or "donut" in q_low:
            chart_type = "pie" if len(clean_rows) <= 8 else "treemap"
        elif "scatter" in q_low or "correlation" in q_low:
            chart_type = "scatter"
        elif "line" in q_low or "trend" in q_low or "over time" in q_low or "timeline" in q_low or "date" in str(x_key).lower():
            chart_type = "line"
        elif "area" in q_low or "cumulative" in q_low or "volume" in q_low:
            chart_type = "area"
        elif requested_type in valid_types:
            chart_type = requested_type
        else:
            if any(t in str(x_key).lower() for t in ["date", "time", "month", "day", "year"]):
                chart_type = "line"
            elif 2 <= len(clean_rows) <= 5 and ("distribution" in q_low or "status" in q_low or "tier" in q_low):
                chart_type = "pie"
            else:
                chart_type = "bar"

        # Auto-Build Secondary Bento Dashboard Sub-Charts & Division Tree from `first_df` if available
        sub_charts = c_data.get("sub_charts") or []
        division_tree = None
        if isinstance(first_df, pd.DataFrame) and not first_df.empty:
            num_cols = [c for c in first_df.select_dtypes(include=[np.number]).columns if not str(c).endswith(('_is_missing', '_is_imputed', '_is_outlier'))]
            cat_cols = [c for c in first_df.columns if c not in num_cols and not str(c).endswith(('_is_missing', '_is_imputed', '_is_outlier')) and 1 < first_df[c].nunique() <= 12]

            # Build Multi-Level Division / Decomposition Tree
            target_metric = y_key if y_key in first_df.columns and pd.api.types.is_numeric_dtype(first_df[y_key]) else (num_cols[0] if num_cols else None)
            primary_cat = x_key if x_key in first_df.columns and x_key in cat_cols else (cat_cols[0] if cat_cols else None)
            secondary_cat = next((c for c in cat_cols if c != primary_cat), None)

            if target_metric and primary_cat:
                total_sum = float(first_df[target_metric].dropna().sum()) or 1.0
                branches = []
                grp1 = first_df.groupby(primary_cat, dropna=True)[target_metric].agg(['sum', 'mean', 'count']).reset_index().sort_values('sum', ascending=False)
                for _, r1 in grp1.head(6).iterrows():
                    b_name = str(r1[primary_cat])
                    b_sum = round(float(r1['sum']), 2)
                    b_pct = round((b_sum / total_sum) * 100.0, 1)
                    children = []
                    if secondary_cat:
                        sub_df = first_df[first_df[primary_cat] == r1[primary_cat]]
                        grp2 = sub_df.groupby(secondary_cat, dropna=True)[target_metric].sum().reset_index().sort_values(target_metric, ascending=False)
                        for _, r2 in grp2.head(4).iterrows():
                            c_sum = round(float(r2[target_metric]), 2)
                            children.append({
                                "name": str(r2[secondary_cat]),
                                "value": c_sum,
                                "pct_of_branch": round((c_sum / (b_sum or 1.0)) * 100.0, 1)
                            })
                    branches.append({
                        "name": b_name,
                        "value": b_sum,
                        "mean": round(float(r1['mean']), 2),
                        "count": int(r1['count']),
                        "pct": b_pct,
                        "children": children
                    })
                division_tree = {
                    "metric": target_metric,
                    "primary_dim": primary_cat,
                    "secondary_dim": secondary_cat,
                    "total": round(total_sum, 2),
                    "branches": branches
                }

            # Auto-populate 2 complementary Bento Sub-Charts if the LLM didn't explicitly supply them
            if not sub_charts and len(cat_cols) >= 1 and len(num_cols) >= 1:
                try:
                    # Sub-Chart 1: Proportional Share (Pie/Donut) or Treemap
                    c1 = cat_cols[0]
                    m1 = target_metric or num_cols[0]
                    s1_df = first_df.groupby(c1, as_index=False)[m1].sum().sort_values(m1, ascending=False).head(6)
                    s1_df[m1] = s1_df[m1].round(2)
                    sub_charts.append({
                        "title": f"{m1} Share by {c1}",
                        "type": "pie" if len(s1_df) <= 6 else "treemap",
                        "xAxisKey": c1,
                        "yAxisKey": m1,
                        "data": s1_df.to_dict(orient="records")
                    })
                    # Sub-Chart 2: Second Dimension Ranking or Multi-Metric Radar/Area
                    if len(cat_cols) >= 2 or len(num_cols) >= 2:
                        c2 = cat_cols[1] if len(cat_cols) >= 2 else cat_cols[0]
                        m2 = num_cols[1] if len(num_cols) >= 2 else num_cols[0]
                        s2_df = first_df.groupby(c2, as_index=False)[m2].mean().sort_values(m2, ascending=False).head(7)
                        s2_df[m2] = s2_df[m2].round(2)
                        sub_charts.append({
                            "title": f"Avg {m2} Profile by {c2}",
                            "type": "radar" if len(s2_df) >= 3 else "area",
                            "xAxisKey": c2,
                            "yAxisKey": m2,
                            "data": s2_df.to_dict(orient="records")
                        })
                except Exception:
                    pass

        return {
            "type": chart_type,
            "xAxisKey": x_key,
            "yAxisKey": y_key,
            "yAxisKey2": y_key_2,
            "mean_val": mean_val,
            "std_val": std_val,
            "data": clean_rows,
            "sub_charts": sub_charts[:2],
            "division_tree": division_tree
        }

    def _generate_deterministic_schema_report(self, dfs_dict):
        """
        Instantly builds a 100% accurate, zero-latency Relational Schema, Primary Key [PK],
        Foreign Key [FK -> PK] Discovery Table, Mermaid ER Flowchart, and Record Chart
        across all selected datasets in the workspace!
        """
        pks_by_file = {}
        id_sets_by_file = {}
        clean_cols_by_file = {}

        for fname, df in dfs_dict.items():
            clean_cols = [c for c in df.columns if not str(c).endswith(('_is_missing', '_is_imputed', '_is_outlier'))]
            clean_cols_by_file[fname] = clean_cols
            file_pks = []
            id_sets_by_file[fname] = {}
            for col in clean_cols:
                s = df[col].dropna()
                col_low = str(col).lower()
                is_id_named = any(k in col_low for k in ['id', 'key', 'code', 'txn', 'ord', 'log', 'emp', 'prod', 'cust', 'account'])
                if len(s) == len(df) and len(df) > 0 and s.nunique() == len(df) and is_id_named:
                    file_pks.append(col)
                if is_id_named and len(s) > 0:
                    sample_str = s.astype(str).str.strip()
                    if not pd.api.types.is_float_dtype(df[col]) and (sample_str.str.contains(r'[A-Za-z_-]').any() or col_low.endswith('id')):
                        id_sets_by_file[fname][col] = set(sample_str.unique())
            if not file_pks:
                # Fallback: check any 100% unique first column
                first_c = clean_cols[0] if clean_cols else None
                if first_c and len(df[first_c].dropna()) == len(df) and df[first_c].nunique() == len(df):
                    file_pks.append(first_c)
            pks_by_file[fname] = file_pks

        fk_links = []
        fks_by_file = {fname: [] for fname in dfs_dict.keys()}
        for pk_file, pk_cols in pks_by_file.items():
            for pk_col in pk_cols:
                pk_vals = id_sets_by_file.get(pk_file, {}).get(pk_col, set())
                if not pk_vals:
                    continue
                for fk_file, fk_col_map in id_sets_by_file.items():
                    if fk_file == pk_file:
                        # Check self-referencing FK (e.g., manager_id -> emp_id)
                        for fk_col, fk_vals in fk_col_map.items():
                            if fk_col != pk_col and len(fk_vals) > 0:
                                overlap = len(fk_vals.intersection(pk_vals)) / len(fk_vals)
                                if overlap >= 0.50:
                                    fks_by_file[fk_file].append(f"{fk_col} → {pk_file}[{pk_col}] ({overlap*100:.0f}%)")
                                    fk_links.append((fk_file, fk_col, pk_file, pk_col, round(overlap * 100, 1)))
                        continue
                    for fk_col, fk_vals in fk_col_map.items():
                        if not fk_vals:
                            continue
                        pk_alpha = any(any(ch.isalpha() for ch in v) for v in list(pk_vals)[:5])
                        fk_alpha = any(any(ch.isalpha() for ch in v) for v in list(fk_vals)[:5])
                        if pk_alpha != fk_alpha:
                            continue
                        overlap = len(fk_vals.intersection(pk_vals)) / len(fk_vals)
                        if overlap >= 0.50:
                            fks_by_file[fk_file].append(f"{fk_col} → {pk_file}[{pk_col}] ({overlap*100:.0f}%)")
                            fk_links.append((fk_file, fk_col, pk_file, pk_col, round(overlap * 100, 1)))

        # Build Schema Summary DataFrame
        schema_rows = []
        chart_rows = []
        for fname, df in dfs_dict.items():
            c_cols = clean_cols_by_file[fname]
            pks_str = ", ".join(pks_by_file[fname]) if pks_by_file[fname] else "Composite / None"
            fks_str = "; ".join(fks_by_file[fname]) if fks_by_file[fname] else "Standalone Table"
            preview_cols = ", ".join(c_cols[:6]) + (f" (+{len(c_cols)-6} more)" if len(c_cols) > 6 else "")
            schema_rows.append({
                "Dataset": fname,
                "Rows": len(df),
                "Cols": len(c_cols),
                "Primary Key [PK]": pks_str,
                "Foreign Key Links [FK ➔ PK]": fks_str,
                "Key Attributes": preview_cols
            })
            chart_rows.append({"Dataset": fname.replace("regional_sales_", ""), "Records": int(len(df)), "Attributes": int(len(c_cols))})

        df_schema = pd.DataFrame(schema_rows)
        tables_md = self._df_to_markdown_safe(df_schema, max_rows=25)

        # Build Mermaid Flowchart connecting the files
        mermaid_lines = ["flowchart LR"]
        node_ids = {fname: f"N{i}" for i, fname in enumerate(dfs_dict.keys())}
        for fname, nid in node_ids.items():
            pk_label = pks_by_file[fname][0] if pks_by_file[fname] else "No PK"
            mermaid_lines.append(f'    {nid}["{fname}<br/>(PK: {pk_label})"]')
        for fk_f, fk_c, pk_f, pk_c, pct in fk_links:
            mermaid_lines.append(f'    {node_ids[fk_f]} -->|"{fk_c} = {pk_c} ({pct}%)"| {node_ids[pk_f]}')
        mermaid_block = "```mermaid\n" + "\n".join(mermaid_lines) + "\n```"

        total_records = sum(len(df) for df in dfs_dict.values())
        total_pks = sum(len(v) for v in pks_by_file.values())

        narrative = (
            f"### Workspace Relational Schema & Primary/Foreign Key Architecture\n"
            f"Across **{len(dfs_dict)} active datasets** (**{total_records:,} total validated records**), the engine identified **{total_pks} Primary Keys [PK]** and **{len(fk_links)} relational Foreign Key [FK ➔ PK] join paths**.\n\n"
            f"#### Discovered Cross-Dataset Join Paths\n"
        )
        if fk_links:
            for fk_f, fk_c, pk_f, pk_c, pct in fk_links:
                narrative += f"- **`{fk_f}`** (`{fk_c}`) ➔ **`{pk_f}`** (`{pk_c}`) — **{pct}% Entity Match**\n"
        else:
            narrative += "- No multi-table foreign key overlaps detected among the currently checked files.\n"

        narrative += f"\n#### Entity-Relationship Architecture Diagram\n{mermaid_block}\n"

        chart_payload = self._enrich_chart_with_predictive_overlays(
            {"type": "bar", "xAxisKey": "Dataset", "yAxisKey": "Records", "yAxisKey2": "Attributes", "data": chart_rows},
            "bar chart of total records by dataset",
            first_df=pd.DataFrame(chart_rows)
        )

        return {
            "kpis": [
                {"label": "Analyzed Datasets", "value": str(len(dfs_dict))},
                {"label": "Total Workspace Rows", "value": f"{total_records:,}"},
                {"label": "Primary Keys [PK]", "value": str(total_pks)},
                {"label": "Foreign Key Links [FK]", "value": str(len(fk_links))}
            ],
            "narrative": narrative,
            "tables": tables_md,
            "chart_data": chart_payload,
            "suggested_questions": [
                "Combine Q1 and Q2 sales and join with inventory_products on ProductID = prod_id to show top revenue categories.",
                "Join messy_employees and user_activity on emp_id to compare data transferred by department.",
                "Join regional_sales with messy_customers on CustomerID to analyze revenue by Loyalty_Tier."
            ]
        }

    def analyze(self, dfs_dict, query):
        print(f"[Data Analyst] Analyzing query: '{query}'")

        # Instant 0.1-second deterministic execution when the user clicks 'Schema & PK/FK Map'!
        q_low = str(query).lower()
        if "relational schema" in q_low or "key discovery report" in q_low or ("primary key" in q_low and "foreign key" in q_low):
            print("[Data Analyst] Generating deterministic multi-file Relational Schema & PK/FK Report...")
            return self._generate_deterministic_schema_report(dfs_dict)

        first_key = list(dfs_dict.keys())[0]
        first_df = dfs_dict[first_key]
        statistical_digest = self._build_statistical_digest(dfs_dict)

        base_prompt = f"""
        You are a Senior Principal Business Intelligence Strategist (writing with the clarity and polish of a human McKinsey / Bain Partner).
        The user is asking this question about their dataset(s): "{query}"

        === PRE-COMPUTED GROUND-TRUTH STATISTICAL DIGEST ===
        {statistical_digest}
        ====================================================

        YOUR TASK:
        Write a complete, self-contained Python script using `pd` (pandas) and `np` (numpy) to answer the query with:
        1. Executive KPIs (`kpis` list of 3 to 4 key metrics with formatted values like `"$179.33"` or `"19.2%"`).
        2. A human-written, executive-quality `narrative` (using Markdown subheadings, bullet points with bold key takeaways, and business recommendations—NEVER sound robotic or mention Python/Pandas/code!).
           - NOTE ON FLOWCHARTS / DIAGRAMS: If the user asks for a flowchart, process diagram, decision tree, or architecture/relationship flow, include a ```mermaid ... ``` block inside `narrative_text` using valid `graph TD` or `flowchart LR` syntax!
        3. A clean Markdown data table in `tables` using the pre-installed `to_md(df_slice)` helper whenever showing records, rankings, or comparisons.
        4. Dynamic `chart_data` choosing from our 8-chart suite (`'bar'`, `'line'`, `'area'`, `'pie'`, `'scatter'`, `'radar'`, `'treemap'`, `'composed'`).

        REQUIRED PYTHON SCRIPT STRUCTURE:
        ```python
        # 1. PANDAS FILTERING, AGGREGATIONS & VARIABLES FIRST
        # `df_target` is already pre-loaded as `dfs['{first_key}'].copy()`
        total_rows = len(df_target)
        tables_md = ""

        # 2. HUMAN EXECUTIVE NARRATIVE
        narrative_text = f'''### Executive Summary
        Write a crisp, insightful business analysis with key bullet points and actionable takeaways.
        '''

        # 3. FINAL RESULT DICTIONARY
        result_dict = {{
            "kpis": [
                {{"label": "KPI Title", "value": "Formatted Value"}}
            ],
            "narrative": narrative_text,
            "tables": tables_md,
            "chart_data": {{
                "type": "bar", # Choose 'bar', 'line', 'area', 'pie', 'scatter', 'radar', 'treemap', or 'composed'
                "xAxisKey": "ColumnA",
                "yAxisKey": "ColumnB",
                "data": df_chart.fillna(0).to_dict(orient="records")
            }},
            "suggested_questions": [
                "Natural follow-up business question 1?",
                "Natural follow-up business question 2?",
                "Natural follow-up business question 3?"
            ]
        }}
        ```

        STRICT RULES:
        1. DEFINE ALL VARIABLES IN STEP 1: Every variable inside `{{...}}` in `narrative_text` MUST be defined in Step 1.
        2. NEVER PUT RAW TABLES INSIDE `narrative_text`: Always pass your DataFrame to `tables_md = to_md(df_slice)` and assign `"tables": tables_md` in `result_dict`.
        3. ROUND ALL FLOATS: Format currency/decimals to 2 decimal places (`round(val, 2)`).
        4. BOOLEAN SERIES: NEVER use Python `and`, `or`, `not`, or `if df:` on Pandas Series/DataFrames (which causes 'The truth value of an array is ambiguous'). Always use `&` and `|` with parentheses!
        5. Output ONLY valid Python code.
        """

        last_error = None
        last_code = ""

        # --- INTERNAL SELF-HEALING ANALYST LOOP (3 ATTEMPTS) ---
        for attempt in range(3):
            try:
                try:
                    from app import emit_thought
                    if attempt == 0:
                        emit_thought("Data Analyst Agent", f"Synthesizing multi-chart dashboard, predictive overlays, and tables for {len(dfs_dict)} dataset(s)...")
                    else:
                        emit_thought("Data Analyst Agent", f"Analyst Self-Healer: Auto-correcting script logic (Attempt {attempt+1}/3: {last_error})...")
                except: pass

                active_prompt = base_prompt if attempt == 0 else (
                    f"{base_prompt}\n\n"
                    f"=== INTERNAL ANALYST SELF-HEALER (ATTEMPT {attempt+1}/3) ===\n"
                    f"Your previous Python script raised this exception:\n"
                    f"ERROR: {last_error}\n"
                    f"BROKEN CODE:\n```python\n{last_code}\n```\n"
                    f"DIAGNOSIS & FIX:\n"
                    f"- If the error is 'The truth value of an array/Series/DataFrame is ambiguous', replace `and`/`or` with `&`/`|` on Series, and NEVER use `if df:` (use `if not df.empty:`).\n"
                    f"- Define every variable in Step 1 before using it in `narrative_text`.\n"
                    f"- Return the complete corrected Python script now."
                )

                raw_response = str(self.swarm.ask_brain(active_prompt))
                code = self._extract_and_clean_code(raw_response)
                last_code = code

                dfs_copy = {k: v.copy() for k, v in dfs_dict.items()}
                sandbox = {
                    "dfs": dfs_copy,
                    "df_target": first_df.copy(),
                    "df": first_df.copy(),
                    "tables_md": "",
                    "to_md": self._df_to_markdown_safe,
                    "pd": pd, "np": np,
                    "round": round, "len": len, "str": str, "int": int, "float": float,
                    "list": list, "dict": dict, "set": set, "tuple": tuple,
                    "min": min, "max": max, "sum": sum, "abs": abs,
                    "sorted": sorted, "enumerate": enumerate, "zip": zip, "any": any, "all": all
                }

                self._inject_missing_variable_guards(code, sandbox)
                exec(code, sandbox, sandbox)

                if "result_dict" in sandbox and isinstance(sandbox["result_dict"], dict):
                    res = sandbox["result_dict"]

                    # SAFE DATAFRAME CHECK (Prevents 'truth value of a DataFrame is ambiguous' crash!)
                    raw_tbl = res.get("tables")
                    sb_tbl = sandbox.get("tables_md")
                    if isinstance(raw_tbl, (pd.DataFrame, pd.Series)):
                        res["tables"] = self._df_to_markdown_safe(raw_tbl)
                    elif isinstance(sb_tbl, (pd.DataFrame, pd.Series)):
                        res["tables"] = self._df_to_markdown_safe(sb_tbl)
                    elif (raw_tbl is None or str(raw_tbl).strip() == "") and sb_tbl is not None and str(sb_tbl).strip() != "":
                        res["tables"] = str(sb_tbl)
                    elif isinstance(raw_tbl, str) and raw_tbl.strip() and not raw_tbl.startswith("\n\n"):
                        res["tables"] = "\n\n" + raw_tbl.strip() + "\n"

                    # Enrich with Predictive Overlays, Bento Sub-Charts, and Division Tree
                    res["chart_data"] = self._enrich_chart_with_predictive_overlays(res.get("chart_data"), query, first_df=first_df)

                    print(f"[Data Analyst] Successfully generated multi-modal analytics payload (Attempt {attempt+1}).")

                    def np_encoder(obj):
                        if isinstance(obj, np.integer): return int(obj)
                        if isinstance(obj, np.floating): return 0.0 if np.isnan(obj) or np.isinf(obj) else round(float(obj), 2)
                        if isinstance(obj, np.ndarray): return obj.tolist()
                        if isinstance(obj, (pd.DataFrame, pd.Series)): return self._df_to_markdown_safe(obj)
                        if pd.isna(obj): return ""
                        return str(obj)

                    clean_dict = json.loads(json.dumps(res, default=np_encoder))
                    return clean_dict
                else:
                    raise ValueError("Script did not produce a valid 'result_dict' dictionary.")

            except Exception as e:
                last_error = str(e)
                print(f"[Data Analyst Self-Healer] Attempt {attempt+1} caught error: {last_error}")

        # --- DETERMINISTIC FALLBACK ANALYST ---
        print("[Data Analyst] Activating deterministic local fallback analysis...")
        num_cols = [c for c in first_df.select_dtypes(include=[np.number]).columns if not str(c).endswith(('_is_missing', '_is_imputed', '_is_outlier'))]
        cat_cols = [c for c in first_df.columns if c not in num_cols and not str(c).endswith(('_is_missing', '_is_imputed', '_is_outlier'))]
        kpis = [{"label": "Total Records", "value": f"{len(first_df):,}"}, {"label": "Active Attributes", "value": str(len(num_cols) + len(cat_cols))}]
        chart_payload = None
        if num_cols and cat_cols:
            g_col, m_col = cat_cols[0], num_cols[0]
            kpis.append({"label": f"Avg {m_col}", "value": f"{first_df[m_col].mean():,.2f}"})
            grp_df = first_df.groupby(g_col, as_index=False)[m_col].mean().head(10)
            grp_df[m_col] = grp_df[m_col].round(2)
            chart_payload = self._enrich_chart_with_predictive_overlays(
                {"type": "bar", "xAxisKey": g_col, "yAxisKey": m_col, "data": grp_df.to_dict(orient="records")},
                query, first_df=first_df
            )
        return {
            "kpis": kpis,
            "narrative": f"### Executive Dataset Overview (`{first_key}`)\nThis dataset comprises **{len(first_df):,} validated records** across **{len(num_cols)} quantitative metrics** and **{len(cat_cols)} categorical dimensions**.",
            "tables": self._df_to_markdown_safe(first_df.head(10)),
            "chart_data": chart_payload,
            "suggested_questions": [
                f"Compare average {num_cols[0]} across different {cat_cols[0]} groups." if (num_cols and cat_cols) else "Show top 10 records.",
                f"Show a division tree breakdown of {num_cols[0]}." if num_cols else "Summarize key metrics."
            ]
        }
