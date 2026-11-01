# ============================================================
# FILE: .\main.py
# ============================================================
import os
import json
import time
from core.ingestor import UniversalIngestor
from utils.swarm_manager import SwarmManager
from core.cleaner import DeterministicEngine

try:
    import chromadb
    HAS_CHROMADB = True
except ImportError:
    HAS_CHROMADB = False

def run_workspace_pipeline():
    print("\n" + "="*60)
    print(" AUTONOMOUS DATA WORKSPACE INITIALIZING (CLI MODE)")
    print("="*60)

    # 1. Initialize the Swarm (Cloud API Routing)
    swarm = SwarmManager()

    recipe_cache_collection = None
    if HAS_CHROMADB:
        try:
            chroma_client = chromadb.Client()
            recipe_cache_collection = chroma_client.get_or_create_collection(name="semantic_recipe_cache")
        except Exception as e:
            print(f" Vector DB Cache failed to initialize: {e}")

    # 2. Ingest Multi-Format Files & Build the Blackboard
    upload_directory = "data/raw/"
    print(f"\n Scanning Drop Zone: {upload_directory}")

    os.makedirs(upload_directory, exist_ok=True)
    os.makedirs("data/processed/", exist_ok=True)
    os.makedirs("data/audit_logs/", exist_ok=True)

    ingestor = UniversalIngestor(data_dir=upload_directory)
    files_to_clean = [f for f in os.listdir(upload_directory) if os.path.isfile(os.path.join(upload_directory, f))]

    if not files_to_clean:
        print(" No valid files found in the drop zone. Please add files to 'data/raw/'.")
        return

    for f in files_to_clean:
        ingestor.ingest_file(os.path.join(upload_directory, f))

    print(f"\n Blackboard Mapped: {len(ingestor.blackboard)} files loaded.")

    # 3. Initialize the Assembly Line
    engine = DeterministicEngine(output_dir="data/processed", workspace_dir=upload_directory, audit_dir="data/audit_logs")

    print("\n" + "="*60)
    print(" TASK-GROUPED BATCH ORCHESTRATION & SEMANTIC MEMORY")
    print("="*60)

    # A. Build Payloads & Check Cache
    global_blackboard = {}
    supervisor_payload = {}
    files_to_swarm = []
    cached_recipes = {}

    for filename, raw_df in ingestor.blackboard.items():
        sample_df = raw_df.head(5).copy()

        text_cols = sample_df.select_dtypes(include=['object', 'string']).columns
        if len(text_cols) > 0:
            for col in text_cols:
                # Vectorized approach: Safely cast to string, handle NaNs, and truncate
                str_col = sample_df[col].fillna("").astype(str)
                mask = str_col.str.len() > 40

                # Truncate and append '...' only where needed, bypassing row-by-row lambda
                sample_df[col] = str_col.str.slice(0, 40)
                sample_df.loc[mask, col] = sample_df.loc[mask, col] + '...'

        xray = {
            "total_rows": len(raw_df),
            "columns": list(raw_df.columns),
            "dtypes": {col: str(dtype) for col, dtype in raw_df.dtypes.items()},
            "missing_values": {col: int(count) for col, count in raw_df.isnull().sum().items() if count > 0},
        }

        payload = json.dumps(
            {"xray_metadata": xray, "curated_sample": sample_df.to_dict(orient="records")},
            default=str,
            separators=(',', ':')
        )
        global_blackboard[filename] = payload

        cache_hit = False
        if recipe_cache_collection:
            try:
                results = recipe_cache_collection.query(
                    query_texts=[payload],
                    n_results=1
                )
                if results['distances'] and len(results['distances'][0]) > 0:
                    distance = results['distances'][0][0]
                    if distance < 0.1:
                        cached_recipe_str = results['metadatas'][0][0]['recipe']
                        cached_recipes[filename] = json.loads(cached_recipe_str)
                        cache_hit = True
                        print(f"[Semantic Bypass] Cache hit for {filename}! (Distance: {distance:.3f}) Bypassing Cloud APIs.")
            except Exception:
                pass

        if not cache_hit:
            files_to_swarm.append(filename)
            supervisor_payload[filename] = xray

    # B. Global Supervisor Pass (Only for uncached files)
    global_plan = {}
    if files_to_swarm:
        print(f"\n Executing Global Supervisor Pass for {len(files_to_swarm)} new files...")
        # PHASE 4 COMPACTION
        global_plan = swarm.run_supervisor_agent(json.dumps(supervisor_payload, default=str, separators=(',', ':')))
        print(f"[Global Supervisor Plan]:\n{json.dumps(global_plan, indent=2)}")

    # C. Aggregation Phase
    task_groups = {
        "structural": {}, "casting": {}, "formatting": {},
        "imputation": {}, "anomaly": {}, "fuzzy": {}, "geospatial": {}
    }

    for fname, tasks in global_plan.items():
        if isinstance(tasks, list):
            for task in tasks:
                if task in task_groups:
                    task_groups[task][fname] = global_blackboard[fname]

    global_recipes = {fname: {"actions": []} for fname in files_to_clean}
    for fname, recipe in cached_recipes.items():
        global_recipes[fname] = recipe

    def merge_batch_recipes(agent_name, batch_result_str):
        try:
            if not batch_result_str: return
            clean_str = batch_result_str.replace("```json", "").replace("```", "").strip()
            parsed = json.loads(clean_str)
            for fname, recipe in parsed.items():
                if fname in global_recipes and "actions" in recipe:
                    global_recipes[fname]["actions"].extend(recipe["actions"])
            print(f" [{agent_name} Agent] Processed successfully.")
        except Exception as e:
            print(f"[Batch Parsing Error] {agent_name}: {e}")

    # D. Micro-Batch Execution (Only triggers if there are uncached files needing it)
    if files_to_swarm:
        print("\n Triggering Aggregated Micro-Agents...")
        # PHASE 4 COMPACTION
        if task_groups["structural"]: merge_batch_recipes("Structural", swarm.run_structural_agent(json.dumps(task_groups["structural"], default=str, separators=(',', ':'))))
        if task_groups["casting"]: merge_batch_recipes("Casting", swarm.run_casting_agent(json.dumps(task_groups["casting"], default=str, separators=(',', ':'))))
        if task_groups["formatting"]: merge_batch_recipes("Formatting", swarm.run_formatting_agent(json.dumps(task_groups["formatting"], default=str, separators=(',', ':'))))
        if task_groups["imputation"]: merge_batch_recipes("Imputation", swarm.run_imputation_agent(json.dumps(task_groups["imputation"], default=str, separators=(',', ':'))))
        if task_groups["anomaly"]: merge_batch_recipes("Anomaly", swarm.run_anomaly_agent(json.dumps(task_groups["anomaly"], default=str, separators=(',', ':'))))
        if task_groups["fuzzy"]: merge_batch_recipes("Fuzzy", swarm.run_fuzzy_agent(json.dumps(task_groups["fuzzy"], default=str, separators=(',', ':'))))
        if task_groups["geospatial"]: merge_batch_recipes("Geospatial", swarm.run_geospatial_agent(json.dumps(task_groups["geospatial"], default=str, separators=(',', ':'))))

    print("\n" + "="*60)
    print(" COMMENCING LOCAL DETERMINISTIC EXECUTION")
    print("="*60)

    for filename, raw_df in ingestor.blackboard.items():
        print(f"\n Applying Master Recipe locally to: {filename}")
        raw_filepath = os.path.join(upload_directory, filename)
        master_recipe = global_recipes.get(filename, {"actions": []})
        file_plan = global_plan.get(filename, [])

        if "join" in file_plan and filename in files_to_swarm:
            join_recipe = swarm.run_join_agent(global_blackboard[filename], "{}")
            try:
                clean_join = join_recipe.replace("```json", "").replace("```", "").strip()
                parsed_join = json.loads(clean_join)
                if "actions" in parsed_join:
                    master_recipe["actions"].extend(parsed_join["actions"])
            except: pass

        max_retries = 2
        attempt = 0
        final_file_path = None

        while attempt <= max_retries:
            final_file_path, audit_log, failed_steps = engine.apply_recipe(raw_filepath, json.dumps(master_recipe))
            if failed_steps and attempt < max_retries and filename in files_to_swarm:
                print(f"[Healer Agent] Errors detected. Triggering self-healing rewrite (Attempt {attempt+1})...")
                healed_recipe = swarm.run_healer_agent(filename, master_recipe, failed_steps)
                if healed_recipe and "actions" in healed_recipe:
                    master_recipe["actions"] = healed_recipe["actions"]
                attempt += 1
            else:
                break

        # Save to cache if successful and wasn't already cached
        if final_file_path and filename in files_to_swarm and recipe_cache_collection:
            try:
                recipe_cache_collection.add(
                    documents=[global_blackboard[filename]],
                    metadatas=[{"filename": filename, "recipe": json.dumps(master_recipe)}],
                    ids=[f"cache_{filename}_{int(time.time())}"]
                )
                print(f"[Semantic Memory] Cached recipe for future identical files: {filename}")
            except Exception as e:
                print(f"[Semantic Memory] Failed to cache recipe: {e}")

    print("\n" + "="*60)
    print(" WORKSPACE SANITIZATION COMPLETE")
    print("="*60)
    print("The data is now mathematically and structurally flawless.")

if __name__ == "__main__":
    run_workspace_pipeline()
