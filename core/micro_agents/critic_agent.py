class CriticAgent:
    def __init__(self, swarm_manager, full_registry):
        self.swarm = swarm_manager
        self.registry = full_registry

    def evaluate_batch_recipe(self, batched_review_payload):
        active_registry = f"AVAILABLE BACKEND TOOL REGISTRY:\n{self.registry}"

        prompt = (
            f"You are a Senior Data Scientist Auditor. A Junior Agent proposed data cleaning recipes for a batch of files.\n\n"
            f"BATCHED REVIEW PAYLOAD (Key = filename, Value = X-Ray & Proposed Recipe):\n{batched_review_payload}\n\n"
            f"AVAILABLE BACKEND TOOL REGISTRY:\n"
            f"{active_registry}\n\n"
            f"DIRECTED REASONING PROTOCOL:\n"
            f"- Audit focus: 1. Flag actions that delete rows unconditionally. 2. Flag transformations on ID/PII columns that violate Semantic Armor. 3. Adjust parameters if thresholds are overly aggressive.\n"
            f"- Proceed directly to issuing the validated JSON recipe.\n\n"
            f"TASK: Critically evaluate the proposed recipes for data destruction, statistical drift, or logic errors.\n"
            f"If a recipe is safe and correct, return it exactly as is.\n"
            f"If a recipe is dangerous, modify the actions list to fix it using ONLY tools from the registry above.\n\n"
            f"CRITICAL RULES:\n"
            f"- READ THE 'domain_context'. Ensure the proposed actions align with the business logic.\n"
            f"- If a proposed action is dangerous and you cannot confidently fix it, remove the action and set confidence < 0.85.\n"
            f"- CONDITIONAL HITL & REASONING: Do not write a 'justification' or 'critic_notes' field. IF your confidence is < 0.85, you MUST output a highly detailed 'hitl_question' explaining the risk and asking the human for permission/guidance. If confidence >= 0.85, omit the hitl_question and options entirely to save tokens.\n"
            f"EXAMPLE OF REQUIRED JSON STRUCTURE (DO NOT COPY THESE PLACEHOLDERS):\n"
            f"{{\n"
            f"  \"\": {{\n"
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

        return self.swarm._execute_cascade([], prompt, "Critic Agent")
