import json
import re

class OrchestratorAgent:
    def __init__(self, swarm_manager, full_registry):
        self.swarm = swarm_manager
        self.registry = full_registry

    def translate_directive(self, filename, human_directive, target_col="Unknown", hitl_question="N/A", schema=None):
        schema_text = f"Dataset Columns (The Map): {schema}\n" if schema else "Dataset Columns (The Map): Unknown\n"

        prompt = (
            f"You are a strict Data Engineering Orchestrator. Your ONLY job is to map natural language to the EXACT tools in our system.\n\n"
            f"=== AUTHORIZED TOOL REGISTRY ===\n{self.registry}\n=================================\n\n"
            f"{schema_text}"
            f"Target Context: {target_col}\n"
            f"Intern AI Notes: '{hitl_question}'\n"
            f"Human Directive: '{human_directive}'\n\n"
            f"CRITICAL TRANSLATION RULES:\n"
            f"1. ZERO HALLUCINATIONS: You MUST copy the exact string from the registry (e.g., use 'upper_case', 'lower_case', or 'title_case'. NEVER invent 'standardize_case').\n"
            f"2. PARAMETER STRICTNESS: If a tool says '(requires 'col', 'condition')', your JSON MUST contain BOTH 'col' and 'condition' keys.\n"
            f"3. EXACT COLUMNS: Map the directive to the exact column names provided in the Schema. NEVER use 'Unknown' if the target is obvious.\n"
            f"4. MISMATCHED CATEGORIES ACROSS COLUMNS: If the user asks to fix or align mismatched categories in a category column based on a name/text column (e.g., 'prod_name'), use 'derive_category_from_text' with 'col' and 'source_col'.\n"
            f"5. FILLING NULLS WITH SPECIFIC TEXT/VALUES: If the user asks to fill missing values with a specific word (like 'None' or 'Unknown'), use 'fill_null_value' with 'col' and 'value'. If they ask for median/mean by group/category, use 'fill_null_cohort_median' or 'fill_null_cohort_mean' with 'col' and 'groupby_cols'.\n"
            f"6. REPLACING SUBSTRINGS OR WORDS: If the user asks to change, expand, or replace a word/abbreviation inside a column (e.g. 'change Elec. to Electronics in prod_name' or 'change Elec. Item 1 to Electronics Item 1'), ALWAYS use 'replace_value' with 'col', 'old_val' (e.g. 'Elec.'), and 'new_val' (e.g. 'Electronics'). NEVER use 'fill_null_bfill' or 'fill_null_ffill' unless the user explicitly asks for forward-fill or backward-fill.\n\n"
            f"OUTPUT FORMAT:\n"
            f"Return ONLY a JSON dictionary with an 'actions' array:\n"
            f"{{\n  \"actions\": [\n    {{ \"action\": \"\", \"col\": \"\", \"\": \"\" }}\n  ]\n}}\n"
        )

        raw_response = self.swarm._execute_cascade([], prompt, "Orchestrator Agent")
        clean_str = raw_response.replace("```json", "").replace("```", "").strip()
        json_match = re.search(r'\{[\s\S]*\}', clean_str)
        if json_match: clean_str = json_match.group(0)

        parsed = json.loads(clean_str)
        if isinstance(parsed, dict) and "actions" in parsed:
            return parsed["actions"]
        elif isinstance(parsed, list):
            return parsed
        return [parsed]
