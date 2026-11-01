# ============================================================
# FILE: utils/swarm_manager.py
# ============================================================
import os
import requests
import json
import time
import random
import threading
from datetime import datetime, timedelta
from dotenv import load_dotenv
def emit_thought(agent_name, thought_text):
    try:
        from app import emit_thought as real_emit
        real_emit(agent_name, thought_text)
    except ImportError:
        pass

from core.registry import GLOBAL_REGISTRY, GLOBAL_FULL_REGISTRY, GLOBAL_TOOL_NAMES

# --- Import all micro-agents ---
from core.micro_agents.supervisor_agent import SupervisorAgent
from core.micro_agents.structural_agent import StructuralAgent
from core.micro_agents.casting_agent import CastingAgent
from core.micro_agents.formatting_agent import FormattingAgent
from core.micro_agents.imputation_agent import ImputationAgent
from core.micro_agents.anomaly_agent import AnomalyAgent
from core.micro_agents.fuzzy_agent import FuzzyAgent
from core.micro_agents.geospatial_agent import GeospatialAgent
from core.micro_agents.join_agent import JoinAgent
from core.micro_agents.healer_agent import HealerAgent
from core.micro_agents.critic_agent import CriticAgent
from core.micro_agents.orchestrator_agent import OrchestratorAgent
from core.micro_agents.diagnostic_agent import DiagnosticAgent
from core.micro_agents.semantic_mapper_agent import SemanticMapperAgent

load_dotenv()

class SwarmManager:
    def __init__(self):
        # 1. API Keys Loaded from .env (Strictly Free/Rolling Providers)
        self.keys = {
            "groq": os.getenv("GROQ_API_KEY"),
            "cloudflare": os.getenv("CLOUDFLARE_API_KEY"),
            "gemini": os.getenv("GOOGLE_API_KEY_1"),
            "ollama_cloud": os.getenv("OLLAMA_CLOUD_KEY"),
            "zai": os.getenv("ZAI_API_KEY"),
            "mistral": os.getenv("MISTRAL_API_KEY"),
            "cohere": os.getenv("COHERE_API_KEY"),
            "openrouter": os.getenv("OPENROUTER_API_KEY"),
            "plugsky": os.getenv("PLUGSKY_API_KEY"),
            "llm7_auth": os.getenv("LLM7_API_KEY"),
            "llm7_anon": "unused", # Triggers 10 RPM Anonymous Track
            "finalrouter": os.getenv("FINALROUTER_API_KEY"),
            "freeai": os.getenv("FREEAI_API_KEY", "unused"),
            "pollinations_anon": "unused", # Keyless 4 RPM Track
            "airforce": os.getenv("AIRFORCE_API_KEY", "unused"),
            "kilo_auth": os.getenv("KILO_API_KEY"),
            "kilo_anon": "unused", # Triggers Keyless Anonymous Track
            "agnes": os.getenv("AGNES_API_KEY")
        }

        self.cf_account = os.getenv("CLOUDFLARE_ACCOUNT_ID", "YOUR_ACCOUNT_ID")

        # 2. Strict Model and Endpoint Registry (Audited Free Slugs)
        self.endpoints = {
            # --- GROQ (Free Tier: 30 RPM, 1K RPD, 8K TPM) ---
            "groq_heavy": {"url": "https://api.groq.com/openai/v1/chat/completions", "model": "openai/gpt-oss-120b"},
            "groq_light": {"url": "https://api.groq.com/openai/v1/chat/completions", "model": "openai/gpt-oss-20b"},
            "groq_alt":   {"url": "https://api.groq.com/openai/v1/chat/completions", "model": "qwen/qwen3.8-27b"},

            # --- GEMINI (Free Tier: 15 RPM / 500-1500 RPD) ---
            "gemini_lite":  {"url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "model": "gemini-3.1-flash-lite"},
            "gemini_flash": {"url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "model": "gemini-3.5-flash-lite"},
            "gemini_pro":   {"url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "model": "gemini-3.7-flash"},

            # --- Z.AI (Free Tier) ---
            "zai": {"url": "https://api.z.ai/api/paas/v4/chat/completions", "model": "glm-4.7-flash"},

            # --- CLOUDFLARE WORKERS AI (Free Tier: 10,000 Neurons/day) ---
            "cloudflare": {"url": f"https://api.cloudflare.com/client/v4/accounts/{self.cf_account}/ai/v1/chat/completions", "model": "@cf/meta/llama-3.3-70b-instruct-fp8-fast"},
            "cloudflare_heavy": {"url": f"https://api.cloudflare.com/client/v4/accounts/{self.cf_account}/ai/v1/chat/completions", "model": "@cf/openai/gpt-oss-120b"},
            "cloudflare_light": {"url": f"https://api.cloudflare.com/client/v4/accounts/{self.cf_account}/ai/v1/chat/completions", "model": "@cf/zai-org/glm-5.3-flash"},
            "cloudflare_reasoning": {"url": f"https://api.cloudflare.com/client/v4/accounts/{self.cf_account}/ai/v1/chat/completions", "model": "@cf/deepseek-ai/deepseek-r1-distill-qwen-32b"},

            # --- OLLAMA CLOUD (Unmetered Cloud Models) ---
            "ollama_cloud": {"url": "https://ollama.com/api/chat", "model": "gpt-oss:120b-cloud"},
            "ollama_coder": {"url": "https://ollama.com/api/chat", "model": "kimi-k2.7-code"},
            "ollama_reasoning": {"url": "https://ollama.com/api/chat", "model": "gemma4:31b"},

            # --- OPENROUTER (Strict Free Router) ---
            "openrouter_free": {"url": "https://openrouter.ai/api/v1/chat/completions", "model": "openrouter/free"},

            # --- COHERE (Trial/Free Allowance) ---
            "cohere_plus": {"url": "https://api.cohere.com/v2/chat", "model": "command-r-plus-08-2024"},
            "cohere_light": {"url": "https://api.cohere.com/v2/chat", "model": "command-r-08-2024"},

            # --- MISTRAL (Free Tier: mistral-small) ---
            "mistral": {"url": "https://api.mistral.ai/v1/chat/completions", "model": "mistral-small-latest"},

            # --- PLUGSKY (Strict Free Tier: 30 RPM, 500 RPD) ---
            "plugsky_lite": {"url": "https://api.plugsky.com/v1/chat/completions", "model": "plugsky-lite"},
            "plugsky_micro": {"url": "https://api.plugsky.com/v1/chat/completions", "model": "plugsky-micro"},

            # --- LLM7 (All 4 Turbo Models: 1M Tokens/Day Auth, 500K Tokens/Day Anon) ---
            "llm7_heavy": {"url": "https://api.llm7.io/v1/chat/completions", "model": "default"},
            "llm7_code":  {"url": "https://api.llm7.io/v1/chat/completions", "model": "fast"},
            "llm7_light": {"url": "https://api.llm7.io/v1/chat/completions", "model": "fast"},
            "llm7_nemo":  {"url": "https://api.llm7.io/v1/chat/completions", "model": "fast"},
            "llm7_anon":  {"url": "https://api.llm7.io/v1/chat/completions", "model": "fast"},

            # --- FINAL ROUTER (Free Tier: 25 RPD) ---
            "finalrouter_heavy": {"url": "https://finalrouter.com/api/v1/chat/completions", "model": "openai/gpt-5-mini"},
            "finalrouter_light": {"url": "https://finalrouter.com/api/v1/chat/completions", "model": "deepseek/deepseek-v4-flash"},
            # --- FREE.AI (Self-Hosted Free Models) ---
            "freeai_coder": {"url": "https://api.free.ai/v1/chat/completions", "model": "qwen7b"}, # Updated to the active model the 400 error recommended
            "freeai_light": {"url": "https://api.free.ai/v1/chat/completions", "model": "smollm-3-3b"},
            # --- POLLINATIONS (Keyless Anonymous Track: ~4 RPM) ---
            "pollinations_anon": {"url": "https://gen.pollinations.ai/v1/chat/completions", "model": "openai/gpt-5.4-nano"},

            # --- API.AIRFORCE (Free Tier: 1000 RPD, 1 RPM) ---
            "airforce_failsafe": {"url": "https://api.airforce/v1/chat/completions", "model": "deepseek-v3.2:free"},

            # --- KILO GATEWAY (Free Tier) ---
            "kilo_coder": {"url": "https://api.kilo.ai/v1/chat/completions", "model": "kilo-auto/free"},
            "kilo_anon":  {"url": "https://api.kilo.ai/v1/chat/completions", "model": "kilo-auto/free"},

            # --- AGNES AI (Promotional Free Tier: $0/M) ---
            "agnes_flash": {"url": "https://apihub.agnes-ai.com/v1/chat/completions", "model": "agnes-3.0-flash"}
        }

        # Auto-map sub-endpoints to their root API keys safely
        for ep in list(self.endpoints.keys()):
            base_provider = ep.split("_")[0]

            # Special case mapping for specific trackers
            if base_provider == "ollama":
                base_provider = "ollama_cloud"
            elif ep == "llm7_anon":
                base_provider = "llm7_anon"
            elif ep.startswith("llm7_"):
                base_provider = "llm7_auth"
            elif ep == "kilo_anon":
                base_provider = "kilo_anon"
            elif ep.startswith("kilo_"):
                base_provider = "kilo_auth"
            elif ep == "pollinations_anon":
                base_provider = "pollinations_anon"
            elif ep == "airforce_failsafe":
                base_provider = "airforce"

            if base_provider in self.keys and ep not in self.keys:
                self.keys[ep] = self.keys[base_provider]

        self.ollama_lock = threading.Lock()
        self.zai_lock = threading.Lock()
        # 3. Circuit Breaker Health Registry
        self.health_registry = {
            provider: {
                "status": "active",
                "consecutive_failures": 0,
                "suspended_until": None
            }
            for provider in self.endpoints.keys()
        }

        self.agent_rotations = {}

        # 4. Initialize micro-agents
        self.supervisor      = SupervisorAgent(self)
        self.structural      = StructuralAgent(self, GLOBAL_REGISTRY.get("structural", ""))
        self.casting         = CastingAgent(self, GLOBAL_REGISTRY.get("casting", ""))
        self.formatting      = FormattingAgent(self, GLOBAL_REGISTRY.get("formatting", ""))
        self.imputation      = ImputationAgent(self, GLOBAL_REGISTRY.get("imputation", ""))
        self.anomaly         = AnomalyAgent(self, GLOBAL_REGISTRY.get("anomaly", ""))
        self.fuzzy           = FuzzyAgent(self, GLOBAL_REGISTRY.get("fuzzy", ""))
        self.geospatial      = GeospatialAgent(self, GLOBAL_REGISTRY.get("geospatial", ""))
        self.joiner          = JoinAgent(self, GLOBAL_REGISTRY.get("join", ""))
        self.healer          = HealerAgent(self, GLOBAL_FULL_REGISTRY)
        self.critic          = CriticAgent(self, GLOBAL_FULL_REGISTRY)
        self.orchestrator    = OrchestratorAgent(self, GLOBAL_FULL_REGISTRY)
        self.diagnostic      = DiagnosticAgent(self, GLOBAL_TOOL_NAMES)
        self.semantic_mapper = SemanticMapperAgent(self)

    def _apply_jitter(self):
        """Intelligent Pacing: Injects micro-delay to prevent concurrent burst limits."""
        time.sleep(random.uniform(0.6, 1.4))

    def _call_standard_api(self, provider, prompt, require_json=True):
        if not self.keys.get(provider):
            raise ValueError(f"No API key configured for provider '{provider}'")

        url = self.endpoints[provider]["url"]
        headers = {
            "Authorization": f"Bearer {self.keys[provider]}",
            "Content-Type": "application/json"
        }

        if provider.startswith("openrouter"):
            headers["HTTP-Referer"] = "http://localhost:3000"
            headers["X-Title"] = "Autonomous Data Cleaning Engine"

        if provider.startswith("ollama_"):
            payload = {
                "model": self.endpoints[provider]["model"],
                "messages": [{"role": "user", "content": prompt}],
                "stream": False
            }
        elif provider.startswith("cohere"):
            payload = {
                "model": self.endpoints[provider]["model"],
                "messages": [{"role": "user", "content": prompt}]
            }
        else:
            # Free.ai has a strict 30K daily limit, so we prevent massive reservations
            safe_max_tokens = 1500 if provider.startswith("freeai") else 8192

            payload = {
                "model": self.endpoints[provider]["model"],
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,
                "max_tokens": safe_max_tokens
            }

        base_provider = provider.split("_")[0]
        # Force JSON mode for specific providers
        if require_json and base_provider in ["gemini", "mistral", "cloudflare", "groq"]:
            payload["response_format"] = {"type": "json_object"}

        api_timeout = 90 if provider.endswith("_heavy") or provider.startswith("gemini") else 45
        response = requests.post(url, headers=headers, json=payload, timeout=api_timeout)

        try:
            data = response.json()
        except json.JSONDecodeError:
            raise ValueError(f"API Error from {provider}: Server returned non-JSON text.")

        if response.status_code != 200:
            raise ValueError(f"API Error from {provider} (HTTP {response.status_code}): {data}")

        if provider.startswith("ollama_"):
            content = data.get('message', {}).get('content', '')
        elif 'choices' in data and len(data['choices']) > 0:
            content = data['choices'][0]['message']['content']
        elif 'message' in data and 'content' in data['message']:
            content = data['message']['content']
        elif 'result' in data and 'response' in data['result']:
            content = data['result']['response']
        else:
            raise ValueError(f"API Error from {provider}: Missing response payload tokens.")

        if isinstance(content, list):
            text_parts = [block['text'] if isinstance(block, dict) and 'text' in block else block for block in content]
            content = "".join(text_parts)

        clean_str = str(content).strip() if content else ""

        if clean_str:
            import re
            clean_str = clean_str.replace("```json", "").replace("```python", "").replace("```", "").strip()
            json_match = re.search(r'(\{[\s\S]*\}|\x5B[\s\S]*\x5D)', clean_str)

        if clean_str:
            if not require_json:
                return clean_str

            import re

            if json_match:
                json_str = json_match.group(0)
                try:
                    json.loads(json_str)
                    return json_str
                except json.JSONDecodeError as e:
                    raise ValueError(f"AI returned malformed JSON (missing comma/bracket): {e}")

            raise ValueError("AI failed to return valid JSON. Output was: " + clean_str[:80])

        raise ValueError("API Provider returned an empty response or Null payload due to context limits.")

    def _execute_cascade(self, old_cascade_list, prompt, agent_name, require_json=True):
        """
        CENTRALIZED SMART ROUTER (5-DIMENSIONAL QUOTA & TOKEN LEDGER)
        """
        smart_router = {
            # 1. MASSIVE BATCH AGENTS (High Throughput)
            "Supervisor Agent":      ["llm7_heavy", "gemini_pro", "groq_heavy", "cloudflare_heavy"],
            "Critic Agent":          ["gemini_pro", "llm7_heavy", "groq_heavy", "cloudflare_heavy"],
            "Join Agent":            ["llm7_heavy", "gemini_pro", "groq_heavy", "cloudflare"],

            # 2. STAGGERED MICRO-AGENTS
            "Structural Agent":      ["groq_light", "gemini_flash", "agnes_flash", "cloudflare_light", "llm7_anon"],
            "Casting Agent":         ["gemini_flash", "agnes_flash", "cloudflare_light", "groq_light", "llm7_anon"],
            "Formatting Agent":      ["agnes_flash", "cloudflare_light", "groq_alt", "gemini_lite", "pollinations_anon"],
            "Imputation Agent":      ["cloudflare_light", "groq_light", "gemini_lite", "agnes_flash"],
            "Anomaly Agent":         ["cloudflare_light", "groq_alt", "gemini_flash", "agnes_flash"],
            "Fuzzy Agent":           ["llm7_light", "gemini_lite", "cloudflare_light", "groq_alt", "llm7_anon"],
            "Geospatial Agent":      ["groq_light", "gemini_lite", "cloudflare_light", "agnes_flash", "pollinations_anon"],

            # 3. LOGIC & CHAT AGENTS
            "Healer Agent":          ["llm7_code", "freeai_coder", "groq_heavy", "gemini_pro", "kilo_coder"],
            "Data Analyst Brain":    ["freeai_coder", "llm7_code", "groq_heavy", "gemini_pro", "kilo_coder"],
            "Orchestrator Agent":    ["groq_heavy", "gemini_pro", "cloudflare", "kilo_anon"],
            "Diagnostic Agent":      ["gemini_flash", "agnes_flash", "groq_light", "pollinations_anon"],
            "Semantic Mapper Agent": ["gemini_flash", "cloudflare_light", "agnes_flash", "llm7_anon"],
            "Chat Orchestrator":     ["gemini_pro", "groq_heavy", "cloudflare", "kilo_anon"],
            "Intern Agent":          ["llm7_nemo", "gemini_flash", "cloudflare", "kilo_anon"],
            "Forensic Agent":        ["gemini_pro", "cloudflare", "groq_heavy", "kilo_anon"]
        }

        global_pool = ["llm7_heavy", "gemini_pro", "groq_heavy", "cloudflare", "agnes_flash", "llm7_anon", "kilo_anon", "pollinations_anon"]

        provider_limits = {
            "groq":         {"context": 65000,   "rpm": 30,  "rpd": 1000,  "tpm": 8000,   "tpd": 200000,   "rpmth": 999999},
            "gemini":       {"context": 1000000, "rpm": 15,  "rpd": 500,   "tpm": 250000, "tpd": 4000000,  "rpmth": 999999},
            "cloudflare":   {"context": 128000,  "rpm": 300, "rpd": 10000, "tpm": 100000, "tpd": 1000000,  "rpmth": 999999},
            "agnes":        {"context": 512000,  "rpm": 10,  "rpd": 99999, "tpm": 100000, "tpd": 5000000,  "rpmth": 999999},
            "llm7":         {"context": 128000,  "rpm": 60,  "rpd": 99999, "tpm": 500000, "tpd": 10000000, "rpmth": 999999},
            "finalrouter":  {"context": 1000000, "rpm": 60,  "rpd": 25,    "tpm": 100000, "tpd": 500000,   "rpmth": 999999},
            "airforce":     {"context": 131000,  "rpm": 1,   "rpd": 1000,  "tpm": 100000, "tpd": 1000000,  "rpmth": 999999},
            "freeai":       {"context": 16000,   "rpm": 60,  "rpd": 1000,  "tpm": 30000,  "tpd": 300000,   "rpmth": 999999},
            "kilo":         {"context": 1000000, "rpm": 3,   "rpd": 99999, "tpm": 100000, "tpd": 1000000,  "rpmth": 999999},
            "zai":          {"context": 64000,   "rpm": 20,  "rpd": 500,   "tpm": 60000,  "tpd": 1000000,  "rpmth": 999999},
            "mistral":      {"context": 128000,  "rpm": 30,  "rpd": 500,   "tpm": 100000, "tpd": 2000000,  "rpmth": 100000},
            "cohere":       {"context": 128000,  "rpm": 20,  "rpd": 1000,  "tpm": 100000, "tpd": 1000000,  "rpmth": 1000},
            "openrouter":   {"context": 64000,   "rpm": 20,  "rpd": 200,   "tpm": 50000,  "tpd": 500000,   "rpmth": 5000},
            "plugsky":      {"context": 32000,   "rpm": 30,  "rpd": 500,   "tpm": 50000,  "tpd": 500000,   "rpmth": 15000},
            "ollama":       {"context": 128000,  "rpm": 10,  "rpd": 99999, "tpm": 100000, "tpd": 5000000,  "rpmth": 999999},
            "pollinations": {"context": 32000,   "rpm": 4,   "rpd": 500,   "tpm": 30000,  "tpd": 200000,   "rpmth": 999999}
        }

        estimated_prompt_tokens = len(prompt) // 4
        expected_call_tokens = estimated_prompt_tokens + 2000

        if not hasattr(self, "rpm_ledger"):
            self.rpm_ledger = {k: [] for k in provider_limits.keys()}

        quota_dir = "system_workspace"
        os.makedirs(quota_dir, exist_ok=True)
        quota_file = os.path.join(quota_dir, "api_quotas_today.json")

        today_date = datetime.now().strftime("%Y-%m-%d")
        current_month = datetime.now().strftime("%Y-%m")

        try:
            if os.path.exists(quota_file):
                with open(quota_file, "r", encoding="utf-8") as f:
                    ledger = json.load(f)
                if not isinstance(ledger, dict):
                    ledger = {}

                if ledger.get("month") != current_month:
                    ledger["month"] = current_month
                    ledger["monthly_calls"] = {k: 0 for k in provider_limits.keys()}
                else:
                    ledger.setdefault("monthly_calls", {})
                    for k in provider_limits.keys():
                        ledger["monthly_calls"].setdefault(k, 0)

                if ledger.get("date") != today_date:
                    ledger["date"] = today_date
                    ledger["requests"] = {k: 0 for k in provider_limits.keys()}
                    ledger["tokens"] = {k: 0 for k in provider_limits.keys()}
                else:
                    ledger.setdefault("requests", {})
                    ledger.setdefault("tokens", {})
                    for k in provider_limits.keys():
                        ledger["requests"].setdefault(k, 0)
                        ledger["tokens"].setdefault(k, 0)
            else:
                ledger = {"date": today_date, "month": current_month, "requests": {k: 0 for k in provider_limits.keys()}, "tokens": {k: 0 for k in provider_limits.keys()}, "monthly_calls": {k: 0 for k in provider_limits.keys()}}
        except Exception:
            ledger = {"date": today_date, "month": current_month, "requests": {k: 0 for k in provider_limits.keys()}, "tokens": {k: 0 for k in provider_limits.keys()}, "monthly_calls": {k: 0 for k in provider_limits.keys()}}

        actual_cascade = smart_router.get(agent_name, ["groq_heavy", "gemini_pro", "mistral"])
        current_idx = self.agent_rotations.get(agent_name, 0)
        rotated_cascade = actual_cascade[current_idx:] + actual_cascade[:current_idx]
        self.agent_rotations[agent_name] = (current_idx + 1) % len(actual_cascade)

        candidate_providers = rotated_cascade + [p for p in global_pool if p not in rotated_cascade]

        # Allow up to 2 full passes: Pass 1 tries immediately; if all hit 60s RPM limits, calculate earliest rollover, sleep, and run Pass 2
        for cascade_pass in range(2):
            rpm_blocked_providers = []

            for provider in candidate_providers:
                base_p = provider.split("_")[0]
                if base_p == "ollama": base_p = "ollama_cloud"

                limits = provider_limits.get(base_p, {
                    "context": 32000, "rpm": 60, "rpd": 1000, "tpm": 100000, "tpd": 1000000, "rpmth": 999999
                })

                if estimated_prompt_tokens > limits["context"]: continue
                if expected_call_tokens > limits["tpm"]: continue
                if ledger["requests"].get(base_p, 0) >= limits["rpd"]: continue
                if ledger["tokens"].get(base_p, 0) + expected_call_tokens > limits["tpd"]: continue
                if ledger["monthly_calls"].get(base_p, 0) >= limits["rpmth"]: continue

                now = datetime.now()
                if base_p in self.rpm_ledger:
                    self.rpm_ledger[base_p] = [t for t in self.rpm_ledger[base_p] if (now - t).total_seconds() < 60]

                current_rpm = len(self.rpm_ledger.get(base_p, []))
                if current_rpm >= limits["rpm"]:
                    oldest_call = min(self.rpm_ledger[base_p])
                    wait_secs = max(1.0, 60.0 - (now - oldest_call).total_seconds() + 1.0)
                    rpm_blocked_providers.append((provider, wait_secs))
                    print(f"⏱ [{agent_name}] Bypassing {provider.upper()}: RPM limit reached ({current_rpm}/{limits['rpm']}). Rolls over in {wait_secs:.1f}s.")
                    continue

                max_model_retries = 1
                for attempt in range(max_model_retries + 1):
                    try:
                        if attempt == 0:
                            print(f" [{agent_name}] Routing to {provider.upper()} ({estimated_prompt_tokens} est. tokens)...")
                        else:
                            print(f" [{agent_name}] Retrying {provider.upper()} (Attempt {attempt+1})...")

                        self._apply_jitter()

                        if provider.startswith("ollama_"):
                            with self.ollama_lock:
                                response_text = self._call_standard_api(provider, prompt, require_json=require_json)
                        elif provider.startswith("zai"):
                            with self.zai_lock:
                                time.sleep(2.5)
                                response_text = self._call_standard_api(provider, prompt, require_json=require_json)
                        else:
                            response_text = self._call_standard_api(provider, prompt, require_json=require_json)

                        if base_p not in self.rpm_ledger:
                            self.rpm_ledger[base_p] = []
                        self.rpm_ledger[base_p].append(datetime.now())

                        ledger["requests"][base_p] = ledger["requests"].get(base_p, 0) + 1
                        ledger["tokens"][base_p] = ledger["tokens"].get(base_p, 0) + expected_call_tokens
                        ledger["monthly_calls"][base_p] = ledger["monthly_calls"].get(base_p, 0) + 1

                        with open(quota_file, "w", encoding="utf-8") as f:
                            json.dump(ledger, f, indent=2)

                        print(f" [{agent_name}] Success via {provider.upper()}.")
                        return response_text

                    except Exception as e:
                        error_msg = str(e)
                        if "429" in error_msg or "503" in error_msg or "522" in error_msg or "Too Many Requests" in error_msg or "timeout" in error_msg.lower():
                            print(f" [{agent_name}] {provider.upper()} throttled or timed out. Cascading gracefully...")
                            # Record temporary RPM wait so if all providers 429 in <60s, the smart cooldown can wait for the earliest one
                            if base_p not in self.rpm_ledger:
                                self.rpm_ledger[base_p] = []
                            self.rpm_ledger[base_p].append(datetime.now())
                            rpm_blocked_providers.append((provider, 15.0))
                            time.sleep(1)
                            break
                        else:
                            print(f" [{agent_name}] {provider.upper()} failed: {error_msg[:120]}. Cascading...")
                            break

            # --- SMART 60-SECOND RPM ROLLOVER WAIT ---
            if cascade_pass == 0 and rpm_blocked_providers:
                fastest_provider, min_wait = min(rpm_blocked_providers, key=lambda x: x[1])
                sleep_time = min(max(min_wait, 2.0), 60.0)
                print(f"⏳ [{agent_name}] All active providers hit 60s RPM limits. Smart-waiting {sleep_time:.1f}s for {fastest_provider.upper()} window to roll over...")
                emit_thought(agent_name, f"All providers busy. Smart-waiting {sleep_time:.0f}s for {fastest_provider.upper()} RPM window rollover...")
                time.sleep(sleep_time)
                continue
            break

        raise RuntimeError(f"[CRITICAL] All cascading APIs failed for {agent_name}. Limits exhausted across all providers.")

    def _extract_context(self, data_str):
        """Silently parses the payload to extract dynamic column names or filenames for telemetry."""
        try:
            parsed = json.loads(data_str)
            # If it's a batched dict of multiple files
            if isinstance(parsed, dict) and "xray_metadata" not in parsed:
                return f"files: {', '.join(list(parsed.keys()))}"

            # If it's a single file payload
            cols = parsed.get("xray_metadata", {}).get("columns", [])
            if cols:
                return f"columns ({', '.join(cols[:3])}...)" if len(cols) > 3 else f"columns ({', '.join(cols)})"
            return "dataset"
        except:
            return "dataset matrices"

    # =========================================================================
    # CLUSTERED AGENT EXECUTION
    # =========================================================================

    def run_supervisor_agent(self, data_sample):
        emit_thought("Supervisor Agent", f"Analyzing X-Ray metadata for {self._extract_context(data_sample)} to orchestrate a global routing plan...")
        return self.supervisor.draft_plan(data_sample)

    def run_structural_agent(self, data_sample):
        emit_thought("Structural Agent", f"Scanning {self._extract_context(data_sample)} for schema splits, nested arrays, and high-null clusters...")
        return self.structural.generate_recipe(data_sample)

    def run_casting_agent(self, data_sample):
        emit_thought("Casting Agent", f"Evaluating type inference on {self._extract_context(data_sample)}. Enforcing strict numerical and temporal boundaries...")
        return self.casting.generate_recipe(data_sample)

    def run_formatting_agent(self, data_sample):
        emit_thought("Formatting Agent", f"Applying regex filters to {self._extract_context(data_sample)} to standardize casing and strip Mojibake...")
        return self.formatting.generate_recipe(data_sample)

    def run_imputation_agent(self, data_sample):
        emit_thought("Imputation Agent", f"Calculating statistical distributions on {self._extract_context(data_sample)} to securely impute missing gaps...")
        return self.imputation.generate_recipe(data_sample)

    def run_anomaly_agent(self, data_sample):
        emit_thought("Anomaly Agent", f"Executing Z-Score and IQR variance math on {self._extract_context(data_sample)} to flag statistical outliers...")
        return self.anomaly.generate_recipe(data_sample)

    def run_fuzzy_agent(self, data_sample):
        emit_thought("Fuzzy Agent", f"Computing Levenshtein distances on {self._extract_context(data_sample)} to resolve categorical fragmentation...")
        return self.fuzzy.generate_recipe(data_sample)

    def run_geospatial_agent(self, data_sample):
        emit_thought("Geospatial Agent", f"Validating coordinate domains for {self._extract_context(data_sample)}...")
        return self.geospatial.generate_recipe(data_sample)

    def run_join_agent(self, target_file_xray, blackboard):
        emit_thought("Join Agent", "Querying ChromaDB vector cache to discover relational entity overlaps across multiple uploaded files...")
        return self.joiner.generate_recipe(target_file_xray, blackboard)

    def run_healer_agent(self, filename, original_recipe, error_trace):
        bad_task = error_trace[0].get('task', 'unknown_step') if isinstance(error_trace, list) and len(error_trace) > 0 else 'pipeline failure'
        emit_thought("Healer Agent", f"Exception caught in {filename}. Analyzing traceback to bypass '{bad_task}' and formulate a safe recovery loop...")
        return self.healer.heal_recipe(filename, original_recipe, error_trace)

    def run_critic_agent(self, batched_review_payload):
        emit_thought("Critic Agent", "Auditing the global recipe ledger. Flagging low-confidence transformations for human review...")
        return self.critic.evaluate_batch_recipe(batched_review_payload)

    def chat_with_data(self, query, context_summary=""):
        emit_thought("Chat Orchestrator", f"Translating natural language directive into strict JSON tooling logic...")
        prompt = f"Context: {context_summary}\nUser Query: {query}\nProvide a data-driven answer."

        return self._execute_cascade([], prompt, "Chat Orchestrator")

    def ask_brain(self, prompt):
        """
        Dedicated strict-reasoning method for the Data Analyst Agent.
        Uses highest-tier models to generate deterministic Python code.
        """
        try:
            response = self._execute_cascade([], prompt, "Data Analyst Brain", require_json=False)
            return response
        except Exception as e:
            print(f"[SwarmManager] ask_brain cascade failed: {e}")
            return "```python\nresult_dict = {'narrative': 'API Error during reasoning.'}\n```"

    def generate_batched_intern_report(self, batched_issues_payload):
        emit_thought("Intern Agent", "Scanning the Semantic Guardian's pre-execution report. Structuring precise HITL decision matrices for the user...")
        prompt = (
            f"You are an expert Data Quality Engineer. You are analyzing files to ensure maximum data hygiene.\n"
            f"Here are the structural and semantic profiles discovered across columns in the dataset: {batched_issues_payload}\n\n"
            f"CRITICAL GROUPING & REPORTING RULES:\n"
            f"1. ENTITY-BASED GROUPING: If multiple columns share a relational dependency, GROUP them together into a single key (e.g., \"Contact & Contact_Numbers\").\n"
            f"2. ISOLATED ISSUES: If a problem only affects a single column, keep it under its individual column name key.\n"
            f"3. FOR EACH GROUP OR COLUMN KEY:\n"
            f"   - 'hitl_question': Concise explanation of the technical problem(s) detected.\n"
            f"   - 'options': An array of 2 to 4 distinct multiple-choice solutions.\n\n"
            f"Return ONLY a valid JSON dictionary mapping filename to column/group keys:\n"
            f"{{\n"
            f"  \"file1.csv\": {{\n"
            f"    \"Contact & Contact_Numbers\": {{\"hitl_question\": \"...\", \"options\": [...]}},\n"
            f"    \"Age\": {{\"hitl_question\": \"...\", \"options\": [...]}}\n"
            f"  }}\n"
            f"}}\n"
            f"Do not wrap in markdown backticks."
        )

        return self._execute_cascade([], prompt, "Intern Agent")

    def run_orchestrator_agent(self, filename, human_directive, target_col="Unknown", hitl_question="N/A", schema=None):
        emit_thought("Master Orchestrator", f"Translating directive for '{filename}' into strict JSON: '{human_directive}'")
        return self.orchestrator.translate_directive(filename, human_directive, target_col, hitl_question, schema)

    def run_diagnostic_agent(self, filename, xray, ugly_sample, deterministic_fixes=None):
        emit_thought("Diagnostic Agent", f"Running deep Statistical X-Ray on '{filename}'...")
        return self.diagnostic.analyze_dataset(filename, xray, ugly_sample, deterministic_fixes)

    def run_semantic_mapper_agent(self, unique_vals, context):
        emit_thought("Semantic Mapper", f"Inferring categorical mappings for {len(unique_vals)} unique values in '{context}'...")
        return self.semantic_mapper.map_abbreviations(unique_vals, context)

    def generate_forensic_summary(self, filename, audit_json, report_md):
        emit_thought("Forensic Agent", "Reviewing post-execution audit trail to generate executive summary...")

        prompt = (
            f"You are the Data Analyst AI Assistant. You are reviewing the post-cleaning forensics for '{filename}'.\n\n"
            f"1. AUDIT TRAIL:\n{audit_json}\n\n"
            f"2. QUALITY REPORT:\n{report_md}\n\n"
            f"Write a dynamic, natural-sounding summary (exactly 2 or 3 sentences) explaining what actions were taken to clean the file and what its final quality status is. "
            f"Speak directly to the user as if you are looking at the screens together. Do not use markdown headers, lists, or bold text. "
            f"CRITICAL: Return ONLY plain text. Do NOT wrap your response in JSON formatting."
        )

        return self._execute_cascade([], prompt, "Forensic Agent", require_json=False)
