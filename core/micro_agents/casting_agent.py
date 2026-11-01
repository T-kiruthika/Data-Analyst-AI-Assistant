class CastingAgent:
    def __init__(self, swarm_manager, registry):
        self.swarm = swarm_manager
        self.registry = registry

    def generate_recipe(self, batch_payload):
        active_registry = f"AVAILABLE CASTING TOOLS:\n{self.registry}"

        prompt = (
            f"You are a Senior Diagnostic AI. Analyze this dictionary of X-Ray payloads (Key = filename, Value = Payload):\n{batch_payload}\n\n"
            f"OUTPUT A JSON RECIPE DICTIONARY TO FIX DATA TYPES FOR EACH FILE.\n"
            f"{active_registry}\n\n"
            f"CRITICAL RULES:\n"
            f"- READ THE 'domain_context'. Use it to infer the correct data type for ambiguous columns.\n"
            f"- THE COERCION SIEVE: If the X-Ray shows 'numeric_coercion_failures' (e.g., text like 'TBD' hiding inside a numeric column), you MUST decide: Use 'wipe_domain_violations' to force the text into Nulls/NaNs so math can execute safely, OR set confidence < 0.85 to route to Human Review if the text might be critical.\n"
            f"- ANTI-ARROGANCE PROTOCOL: If a column contains wildly mixed data types, it is dangerous to cast. YOU MUST SET CONFIDENCE < 0.85 to force Human-in-the-Loop review.\n"
            f"- Dynamically compute a confidence score (0.0 to 1.0).\n"
            f"- CONDITIONAL HITL & REASONING: Do not write a 'justification' field for individual actions. IF your confidence is < 0.85, you MUST output a highly detailed 'hitl_question' that explicitly contains your justification for pausing the system. If confidence >= 0.85, omit the hitl_question and options entirely.\n"
            f"- THE ESCAPE HATCH: If no standard tool fits the exact anomaly, you MUST use 'custom_pandas_script' and provide a safe, single-line python execution string.\n"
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

        return self.swarm._execute_cascade([], prompt, "Casting Agent")
