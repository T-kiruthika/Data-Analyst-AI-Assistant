# ============================================================
# FILE: .\core\micro_agents\supervisor_agent.py
# ============================================================
import json
import re

class SupervisorAgent:
    def __init__(self, swarm_manager):
        self.swarm = swarm_manager

    def draft_plan(self, batch_payload):
        # 1. STRIP THE JUNK: Feed the LLM only the pure Mathematical Molds
        try:
            payload_dict = json.loads(batch_payload)
            actual_files = list(payload_dict.keys())

            safe_payload = {}
            for fname, data in payload_dict.items():
                safe_payload[fname] = data.get("xray_metadata", data)

            files_str = ", ".join([f"'{f}'" for f in actual_files])
            safe_payload_str = json.dumps(safe_payload, indent=2)
        except:
            files_str = "the exact file names provided"
            safe_payload_str = batch_payload

        prompt = (
            f"You are the Lead Dispatcher in an AI Data Science team.\n"
            f"Review the following mathematical mold failures. The Python engine has isolated anomalies in 'chaotic_columns'. It has also provided a lightweight 'clean_columns' schema map to give you peripheral context for cross-column logic and relational joins.\n\n"
            f"DATA PROFILES:\n{safe_payload_str}\n\n"
            f"Available Agent Personas (Assign an agent ONLY if a failed mold requires their operational capability):\n"
            f"- 'structural': Reshapes dataframes. Handles file-level anomalies (schema splits, empty rows) and column-level 'trapped_structural_objects'.\n"
            f"- 'casting': Converts mixed domains. Handles 'numeric_coercion_failures'.\n"
            f"- 'formatting': Mutates text. Handles 'hidden_whitespace_detected' and 'non_ascii_or_corrupted'.\n"
            f"- 'imputation': Fills nulls. Handles 'missing_values_count'. (Use 'clean_columns' to deduce if cross-column math can be used to fill gaps).\n"
            f"- 'anomaly': Isolates extreme math deviations. Handles 'extreme_math_outliers'.\n"
            f"- 'fuzzy': Deduplicates and standardizes text semantics. Handles 'high_categorical_fragmentation'.\n"
            f"- 'geospatial': Cleans location entities. Assign if column names indicate geography/network data.\n"
            f"- 'join': Assign if multiple file names strongly imply a relational entity overlap (check 'clean_columns' for primary keys).\n\n"
            f"CRITICAL INSTRUCTION:\n"
            f"You MUST output a JSON dictionary. The keys MUST BE EXACTLY these file names: {files_str}.\n"
            f"FORMAT:\n"
            f"{{\n"
            f"  \"file1.csv\": [\"structural\", \"casting\"],\n"
            f"  \"file2.json\": [\"imputation\"]\n"
            f"}}\n"
            f"ONLY JSON. Do not include markdown formatting or explanations."
        )

        response_text = self.swarm._execute_cascade([], prompt, "Supervisor Agent")

        try:
            plan = json.loads(response_text)
            if not isinstance(plan, dict):
                print("[Supervisor Agent] Plan was not a dictionary. Returning empty plan.")
                return {}
            return plan
        except Exception as e:
            print(f"[Supervisor Agent] Failed to parse batch plan cleanly: {e}. Halting batch to prevent false positives.")
            return {}
