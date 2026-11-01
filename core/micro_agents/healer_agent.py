class HealerAgent:
    def __init__(self, swarm_manager, full_registry):
        self.swarm = swarm_manager
        self.registry = full_registry

    def heal_recipe(self, file_name, failed_recipe, error_trace):
        active_registry = f"AVAILABLE BACKEND TOOL REGISTRY:\n{self.registry}"

        prompt = (
            f"You are a Self-Healing Diagnostic AI. The Deterministic Engine failed to execute a data cleaning recipe.\n\n"
            f"FILE TARGET: {file_name}\n"
            f"FAILED RECIPE (JSON):\n{failed_recipe}\n\n"
            f"PYTHON ERROR TRACE:\n{error_trace}\n\n"
            f"AVAILABLE BACKEND TOOL REGISTRY:\n"
            f"{active_registry}\n\n"
            f"DIRECTED REASONING PROTOCOL:\n"
            f"- Diagnostic steps: 1. Locate the exact exception name and target column in PYTHON ERROR TRACE. 2. If an invalid or hallucinated tool was used, swap it for the exact match in AVAILABLE BACKEND TOOL REGISTRY. 3. If a type error occurred, ensure type-casting occurs prior to transformation.\n"
            f"- Skip generalized commentary and emit the replacement JSON.\n\n"
            f"DIAGNOSE THE ISSUE AND OUTPUT A CORRECTED JSON RECIPE FOR THIS FILE.\n"
            f"CRITICAL RULES:\n"
            f"- If the error says 'Hallucinated or unknown tool', find the exact matching tool from the REGISTRY above and replace it.\n"
            f"- Modify the actions, remove invalid actions, or change parameters to bypass the error using ONLY tools from the registry above.\n"
            f"- Provide a 'confidence' score (0.0 to 1.0) indicating how certain you are that this fix will execute successfully without corrupting data.\n"
            f"- CONDITIONAL HITL & REASONING: Do not write a 'justification' field for individual actions. IF your confidence is < 0.85, you MUST output a highly detailed 'hitl_question' directed to the human explaining the crash and asking for guidance. If confidence >= 0.85, omit the hitl_question and options entirely to save tokens.\n"
            f"EXAMPLE OF REQUIRED JSON STRUCTURE (DO NOT COPY THESE PLACEHOLDERS):\n"
            f"{{\n"
            f"  \"{file_name}\": {{\n"
            f"    \"actions\": [\n"
            f"      {{\n"
            f"        \"action\": \"\",\n"
            f"        \"col\": \"\",\n"
            f"        \"\": \"\"\n"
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
            f"ONLY JSON. Do not include markdown formatting."
        )

        return self.swarm._execute_cascade([], prompt, "Healer Agent")
