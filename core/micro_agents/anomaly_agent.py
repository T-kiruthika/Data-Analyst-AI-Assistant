class AnomalyAgent:
    def __init__(self, swarm_manager, registry):
        self.swarm = swarm_manager
        self.registry = registry

    def generate_recipe(self, batch_payload):
        active_registry = f"AVAILABLE ANOMALY TOOLS:\n{self.registry}"

        prompt = (
            f"You are a Senior Diagnostic AI. Analyze this dictionary of X-Ray payloads (Key = filename, Value = Payload):\n{batch_payload}\n\n"
            f"OUTPUT A JSON RECIPE DICTIONARY TO HANDLE ANOMALIES/OUTLIERS FOR EACH FILE.\n"
            f"{active_registry}\n\n"
            f"DIRECTED REASONING PROTOCOL:\n"
            f"- In your internal logic, restrict focus to: 1. Evaluate 'numeric_extremes' against standard domain expectations. 2. Verify whether identified extremes are true mathematical outliers (Z-Score > 3.0 or 1.5x IQR). 3. Select 'quarantine_outliers' or 'clip_iqr'.\n"
            f"- Do not generate discursive descriptions of file contents.\n\n"
            f"CRITICAL RULES:\n"
            f"- READ THE 'domain_context' (if provided). Use it to deduce what columns represent.\n"
            f"- DATA DESTRUCTION IS STRICTLY PROHIBITED. Use 'quarantine_outliers' to isolate bad rows.\n"
            f"- Dynamically select standard mathematical thresholds (e.g. z-score 3.0) and calculate confidence (0.0 to 1.0).\n"
            f"- CONDITIONAL HITL & REASONING: Do not write a 'justification' field for individual actions. IF your confidence is < 0.85, you MUST output a highly detailed 'hitl_question' that explicitly contains your justification for pausing the system, explaining the exact anomaly you found. If confidence >= 0.85, omit the hitl_question and options entirely to save tokens.\n"
            f"- THE ESCAPE HATCH: If no standard tool fits the exact anomaly, you MUST use 'custom_pandas_script' and provide a safe, single-line python execution string. Set confidence < 0.85 to force Human Review.\n"
            f"EXAMPLE OF REQUIRED JSON STRUCTURE (DO NOT COPY THESE PLACEHOLDERS):\n"
            f"{{\n"
            f"  \"\": {{\n"
            f"    \"actions\": [\n"
            f"      {{\n"
            f"        \"action\": \"\",\n"
            f"        \"col\": \"\"\n"
            f"      }}\n"
            f"    ],\n"
            f"    \"confidence\": ,\n"
            f"    \"hitl_question\": \"\",\n"
            f"    \"options\": [\n"
            f"      \"\",\n"
            f"      \"\"\n"
            f"    ]\n"
            f"  }}\n"
            f"}}\n"
            f"ONLY JSON. Do not use markdown formatting."
        )

        return self.swarm._execute_cascade([], prompt, "Anomaly Agent")
