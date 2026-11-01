import json
import re

class DiagnosticAgent:
    def __init__(self, swarm_manager, tool_names):
        self.swarm = swarm_manager
        self.tool_names = tool_names

    def analyze_dataset(self, filename, xray, ugly_sample, deterministic_fixes=None):
        fixes_context = json.dumps(deterministic_fixes, default=str) if deterministic_fixes else "[]"

        prompt = (
            f"You are the Expert Diagnostic Agent for an Enterprise Data Grid.\n"
            f"Target File: {filename}\n\n"
            f"STATISTICAL X-RAY (Anomalies by Column):\n{json.dumps(xray, indent=2, default=str)}\n\n"
            f"UGLIEST ROW SAMPLE (Deep Dive):\n{json.dumps(ugly_sample, indent=2, default=str)}\n\n"
            f"DETERMINISTIC GATEKEEPER SUGGESTIONS:\n{fixes_context}\n\n"
            f"YOUR JOB:\n"
            f"1. Read the X-Ray and Ugly Sample. Summarize the exact remaining hidden issues in 2 concise sentences.\n"
            f"2. Provide an array of 2 to 4 'quick_fixes' as NATURAL LANGUAGE SENTENCE PROMPTS (e.g., \"Clean currency symbols and cast 'price' to numeric\", \"Standardize 'ZipCode' to 5-digit zero-padded string\").\n"
            f"   CRITICAL RULE FOR QUICK_FIXES: NEVER output code syntax, function calls, or raw tool names like 'clean_currency(col)'. Write plain English instructions mentioning the exact column name in single quotes so the Master Orchestrator can translate it.\n"
            f"3. Identify the primary anomaly type using tags: '[array]', '[whitespace]', '[corruption]', '[negative]', '[missing]', or '' if clean.\n\n"
            f"OUTPUT FORMAT: Return ONLY valid JSON.\n"
            f"{{\n  \"summary\": \"\",\n  \"quick_fixes\": [\"\"],\n  \"dirt_regex\": \"\"\n}}"
        )

        reply = self.swarm._execute_cascade([], prompt, "Diagnostic Agent")
        clean_str = reply.replace("```json", "").replace("```", "").strip()
        start = clean_str.find('{')
        end = clean_str.rfind('}') + 1
        if start != -1 and end != 0: clean_str = clean_str[start:end]

        return json.loads(clean_str, strict=False)
