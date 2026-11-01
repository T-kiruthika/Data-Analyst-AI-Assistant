# ============================================================
# FILE: generate_heavy_tests.py
# ============================================================
import os
import pandas as pd
import numpy as np

# 1. Define and create the target directory
target_dir = os.path.join("data", "raw", "test_cases")
os.makedirs(target_dir, exist_ok=True)
print(f"🚀 Initializing generation in: {target_dir} ...")

# Seed for reproducibility
np.random.seed(42)

# ============================================================
# TEST 1: HITL TRIGGER (10,000 Rows)
# Goal: Drop Swarm confidence below 0.85 via extreme ambiguity
# ============================================================
print("⏳ Generating edge_hitl_trigger.csv (10,000 rows)...")
hitl_rows = 10000
hitl_data = {
    "Transaction_ID": [f"TXN-{10000+i}" for i in range(hitl_rows)],
    # Mixed formats: Phones, Dates, Product Codes, Booleans
    "Val_Code_1": np.random.choice(["+1-555-0198", "2023-10-01", "PROD_99X", "8756", "True", "Unknown", "03/04/2024", "None"], hitl_rows), 
    # Mixed currencies and texts
    "Amount": np.random.choice(["$450.00", "320", "€100", "Free", "NaN", "1,200.50", "-50.00", "TBD"], hitl_rows),
    # Fragmented categories
    "Category": np.random.choice(["Electronics", "Elec.", "Apparel", "Clothing", "Furniture", "Furn."], hitl_rows)
}
pd.DataFrame(hitl_data).to_csv(os.path.join(target_dir, "edge_hitl_trigger.csv"), index=False)

# ============================================================
# TEST 2: UNRESOLVED TRIGGER (10,000 Rows)
# Goal: Prevent 90%+ Quality Score by stripping essential IDs
# ============================================================
print("⏳ Generating edge_unresolved_trigger.csv (10,000 rows)...")
unres_rows = 10000
# 40% missing primary keys (AI is forbidden from guessing these)
unres_ids = [f"C-{20000+i}" if np.random.rand() > 0.40 else np.nan for i in range(unres_rows)] 
unres_emails = [f"user{i}@test.com" if np.random.rand() > 0.35 else np.nan for i in range(unres_rows)]

unres_data = {
    "Customer_ID": unres_ids,
    "Email": unres_emails,
    # Inject impossible outliers
    "Age": np.random.choice([25, 30, 45, 22, 50, 150, -5, np.nan], unres_rows),
    # Inject ambiguous error codes
    "Status": np.random.choice(["Active", "Inactive", "ERR_909", "UNKNOWN_CODE", np.nan], unres_rows)
}
pd.DataFrame(unres_data).to_csv(os.path.join(target_dir, "edge_unresolved_trigger.csv"), index=False)

# ============================================================
# TEST 3: LARGE PAGINATION STRESS TEST (50,000 Rows)
# Goal: Test React Virtual Grid & Flask Server-Side Pagination
# ============================================================
print("⏳ Generating edge_large_pagination.csv (50,000 rows)...")
large_rows = 50000
large_data = {
    "Order_ID": [f"ORD-{100000+i}" for i in range(large_rows)],
    "Price": np.random.choice([19.99, -5.00, 100.50, np.nan, 0.0, 45.0, 99.99, 1200.00], large_rows),
    "Date": np.random.choice(["10/01/2023", "2023-10-01", "Oct 1, 2023", "BAD_DATE", "2023.10.01"], large_rows),
    "City": np.random.choice(["NY", "New York", "N.Y.", "SF", "San Fran", "London", "LND"], large_rows),
    "Quantity": np.random.randint(1, 100, size=large_rows)
}
pd.DataFrame(large_data).to_csv(os.path.join(target_dir, "edge_large_pagination.csv"), index=False)

print("\n✅ Success! Realistic test datasets generated successfully in data/raw/test_cases/")