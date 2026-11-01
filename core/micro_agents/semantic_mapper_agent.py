import json
import re

class SemanticMapperAgent:
    def __init__(self, swarm_manager):
        self.swarm = swarm_manager

    def map_abbreviations(self, unique_vals, context):
        prompt = (
            f"You are a master Data Standardizer. I have a column of categorical values that contains abbreviations and typos.\n"
            f"Context: {context}\n"
            f"Values: {unique_vals}\n\n"
            f"Create a JSON dictionary where the keys are the original messy values, and the values are the clean, fully-spelled-out, standardized versions. "
            f"Do NOT change values that are already clean. Only return JSON.\n"
            f"Example: {{\"NYSF\": \"New York, San Francisco\", \"LND\": \"London\"}}"
        )

        raw_map = self.swarm._execute_cascade([], prompt, "Semantic Mapper Agent")
        clean_str = raw_map.replace("```json", "").replace("```", "").strip()
        json_match = re.search(r'\{[\s\S]*\}', clean_str)
        if json_match: clean_str = json_match.group(0)

        return json.loads(clean_str)
