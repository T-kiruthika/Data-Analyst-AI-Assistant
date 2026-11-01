"""
==============================================================================
Ultimate Chaos & Torture Dataset Generator
Domain: Global Supply Chain & E-Commerce
==============================================================================
"""

import os
import json
import sqlite3
import random
from datetime import datetime, timedelta
import pandas as pd
import numpy as np
import xml.etree.ElementTree as ET

# --- CONFIGURATION ---
BASE_DIR = r"E:\data analyst assistant\data\raw\ultimate test"
CHAOS_DIR = os.path.join(BASE_DIR, "01_Ultimate_System_Chaos")
TORTURE_DIR = os.path.join(BASE_DIR, "02_Real_World_Torture")

os.makedirs(CHAOS_DIR, exist_ok=True)
os.makedirs(TORTURE_DIR, exist_ok=True)

np.random.seed(42)
random.seed(42)

# =====================================================================
# 0. DATA DICTIONARY (INDUSTRY-GRADE)
# =====================================================================
data_dictionary = {
    "metadata": {
        "enterprise_schema_version": "4.2-PROD",
        "domain": "Global Supply Chain & E-Commerce Logistics",
        "last_updated": "2026-08-24T00:00:00Z",
        "steward": "Enterprise Data Governance Team"
    },
    "tables": {
        "Orders_Master": {
            "description": "Core transaction log for all global purchases.",
            "columns": {
                "Order_ID": {
                    "data_type": "VARCHAR(32)",
                    "is_primary_key": True,
                    "nullable": False,
                    "business_rule": "Must match regex ^ORD-[0-9]+$"
                },
                "Amount": {
                    "data_type": "DECIMAL(12,2)",
                    "is_primary_key": False,
                    "nullable": False,
                    "min_value": 0.01,
                    "business_rule": "Cannot be negative. Must strip currency symbols before processing."
                },
                "Status": {
                    "data_type": "VARCHAR(16)",
                    "is_primary_key": False,
                    "nullable": False,
                    "allowed_values": ["PENDING", "PROCESSING", "SHIPPED", "DELIVERED", "CANCELLED", "ERR_99"]
                }
            }
        },
        "Customers": {
            "description": "PII-secured customer profiles.",
            "columns": {
                "Customer_ID": {
                    "data_type": "VARCHAR(32)",
                    "is_primary_key": True,
                    "nullable": False
                },
                "Name": {
                    "data_type": "VARCHAR(128)",
                    "nullable": False,
                    "business_rule": "Standardize to Title Case."
                },
                "Phone": {
                    "data_type": "VARCHAR(15)",
                    "nullable": True,
                    "is_pii": True
                }
            }
        },
        "Inventory_Matrix": {
            "description": "Cross-regional stock availability and pricing.",
            "columns": {
                "SKU": {
                    "data_type": "VARCHAR(32)",
                    "is_primary_key": True,
                    "nullable": False
                },
                "Stock": {
                    "data_type": "INTEGER",
                    "nullable": False,
                    "min_value": 0
                },
                "Price": {
                    "data_type": "DECIMAL(10,2)",
                    "nullable": False,
                    "min_value": 0.01
                }
            },
            "structural_notes": "File frequently contains human-readable preamble headers and merged cells. Must be flattened prior to ingest."
        },
        "IoT_Telemetry": {
            "description": "High-frequency cold-chain warehouse sensor logs.",
            "columns": {
                "Sensor_ID": {
                    "data_type": "VARCHAR(32)",
                    "is_primary_key": False,
                    "nullable": False
                },
                "Temp_C": {
                    "data_type": "FLOAT",
                    "nullable": True,
                    "valid_range": {"min": -40.0, "max": 60.0},
                    "imputation_strategy": "Fill nulls using cohort median based on Sensor_ID. Quarantine extreme statistical outliers."
                }
            }
        },
        "Suppliers": {
            "description": "Approved vendor registry.",
            "columns": {
                "Supplier_ID": {
                    "data_type": "VARCHAR(32)",
                    "is_primary_key": True,
                    "nullable": False
                },
                "Name": {
                    "data_type": "VARCHAR(128)",
                    "nullable": False
                }
            }
        }
    }
}

with open(os.path.join(BASE_DIR, "Master_Data_Dictionary.json"), "w") as f:
    json.dump(data_dictionary, f, indent=4)

print(f"[*] Base directories and Data Dictionary created at {BASE_DIR}")

# Helper to generate dates
def random_dates(start_year, count):
    start = datetime(start_year, 1, 1)
    return [start + timedelta(minutes=random.randint(0, 500000)) for _ in range(count)]

# =====================================================================
# PHASE 1: ULTIMATE SYSTEM CHAOS (All 8 formats, interconnectivity focus)
# =====================================================================
print("[*] Generating Phase 1: Ultimate System Chaos...")

# 1. CSV: Orders (Mixed currencies, missing IDs to trigger Quarantine)
chaos_orders = pd.DataFrame({
    "Order_ID": [f"ORD-{1000+i}" if random.random() > 0.1 else np.nan for i in range(2000)], # 10% Missing IDs
    "Amount": [f"${random.randint(10, 500)}" if random.random() > 0.5 else f"€{random.randint(10, 500)}" for _ in range(2000)],
    "Status": ["SHIPPED", "PENDING", "DELIVERED", "ERR_99"] * 500
})
chaos_orders.to_csv(os.path.join(CHAOS_DIR, "01_chaos_orders.csv"), index=False)

# 2. XLSX: Matrix Splitter Trigger (Two tables, one sheet, preamble)
chaos_matrix_path = os.path.join(CHAOS_DIR, "02_chaos_inventory_matrix.xlsx")
with pd.ExcelWriter(chaos_matrix_path, engine='openpyxl') as writer:
    df_top = pd.DataFrame({"Region": ["NA", "EU"], "Stock": [5000, 3200]})
    df_bottom = pd.DataFrame({"SKU": ["A1", "B2"], "Price": [12.5, 9.99]})
    sheet = writer.book.create_sheet("Inventory_Report")
    sheet["A1"] = "CONFIDENTIAL INVENTORY REPORT"
    df_top.to_excel(writer, sheet_name="Inventory_Report", startrow=2, index=False)
    sheet["A7"] = "PRICING MATRIX"
    df_bottom.to_excel(writer, sheet_name="Inventory_Report", startrow=8, index=False)
    if "Sheet" in writer.book.sheetnames: writer.book.remove(writer.book["Sheet"])

# 3. JSON: Deeply Nested Customers
chaos_json = [{"Customer_ID": f"C-{i}", "Details": {"Name": "JOHN DOE", "Contact": {"Phone": f"+1 555 {random.randint(1000,9999)}"}}} for i in range(1500)]
with open(os.path.join(CHAOS_DIR, "03_chaos_customers.json"), "w") as f: json.dump(chaos_json, f)

# 4. Parquet: Telemetry Anomalies (Extreme Outliers)
chaos_parquet = pd.DataFrame({
    "Sensor_ID": [f"S-{i}" for i in range(5000)],
    "Temp_C": [random.gauss(4.0, 1.0) if i not in [50, 1000, 4999] else -500.0 for i in range(5000)] # Anomaly Trigger
})
chaos_parquet.to_parquet(os.path.join(CHAOS_DIR, "04_chaos_telemetry.parquet"))

# 5. SQLite: Suppliers (For Join Agent)
conn = sqlite3.connect(os.path.join(CHAOS_DIR, "05_chaos_suppliers.sqlite"))
pd.DataFrame({"Supplier_ID": [f"SUP-{i}" for i in range(100)], "Name": ["Vendor_A", "Vendor_B"] * 50}).to_sql("Suppliers", conn, index=False)
conn.close()

# 6. XML: Logistics (For Join Agent)
root = ET.Element("Logistics")
for i in range(100):
    ship = ET.SubElement(root, "Shipment")
    ET.SubElement(ship, "Supplier_ID").text = f"SUP-{i}"
    ET.SubElement(ship, "Transit_Time").text = str(random.randint(2, 14))
tree = ET.ElementTree(root)
tree.write(os.path.join(CHAOS_DIR, "06_chaos_logistics.xml"))

# 7. SQL: Freight Billing
sql_content = "CREATE TABLE Freight (Invoice_ID TEXT, Cost FLOAT);\n"
for i in range(500): sql_content += f"INSERT INTO Freight VALUES ('INV-{i}', {random.uniform(100, 1000)});\n"
with open(os.path.join(CHAOS_DIR, "07_chaos_freight.sql"), "w") as f: f.write(sql_content)

# 8. TXT: Tab Separated Disputes
chaos_txt = pd.DataFrame({"Dispute_ID": [f"D-{i}" for i in range(800)], "Reason": ["Damaged\tItem", "Late"] * 400})
chaos_txt.to_csv(os.path.join(CHAOS_DIR, "08_chaos_disputes.txt"), sep='\t', index=False)


# =====================================================================
# PHASE 2: REAL-WORLD TORTURE (All 8 formats, extreme data rot)
# =====================================================================
print("[*] Generating Phase 2: Real-World Torture...")

# 1. CSV: 85 Columns, Clustered Blackouts, Invisible Characters (\u200b)
torture_cols = {f"Feature_{i}": np.random.rand(10000) for i in range(80)}
torture_cols["Order_ID"] = [f"ORD-\u200b{i}" for i in range(10000)] # Invisible space assassination
torture_cols["Critical_Metric"] = [1.0] * 4000 + [np.nan] * 4000 + [1.0] * 2000 # Clustered blackout
pd.DataFrame(torture_cols).to_csv(os.path.join(TORTURE_DIR, "01_torture_orders.csv"), index=False)

# 2. XLSX: Merged Cells, String Dates vs Float Dates
torture_matrix_path = os.path.join(TORTURE_DIR, "02_torture_inventory.xlsx")
with pd.ExcelWriter(torture_matrix_path, engine='openpyxl') as writer:
    df_t_excel = pd.DataFrame({"Date": ["2026-10-01", 45200.0, "Oct 4th", "2026/10/05"], "Qty": [10, 20, 30, 40]})
    df_t_excel.to_excel(writer, sheet_name="Data", index=False)
    sheet = writer.book["Data"]
    sheet.merge_cells("A1:B1") # Malicious merge

# 3. JSON: Severe Schema Drift
torture_json = []
for i in range(5000):
    if i < 2500:
        torture_json.append({"ID": i, "Contact": "123-456"}) # String
    else:
        torture_json.append({"ID": i, "Contact_Numbers": ["123-456", "789-012"]}) # Array (Schema Drift)
with open(os.path.join(TORTURE_DIR, "03_torture_customers.json"), "w") as f: json.dump(torture_json, f)

# 4. Parquet: Wild Datetime Formats & Spikes
torture_parquet = pd.DataFrame({
    "Timestamp": ["1609459200", "2021-01-01", "Jan 1 2021", "01/01/2021"] * 1250,
    "Value": [random.uniform(0, 100) for _ in range(5000)]
})
torture_parquet.to_parquet(os.path.join(TORTURE_DIR, "04_torture_telemetry.parquet"))

# 5. SQLite: Corrupted Blobs / Null Tables
conn = sqlite3.connect(os.path.join(TORTURE_DIR, "05_torture_suppliers.sqlite"))
pd.DataFrame({"A": [1, 2], "B": [None, None]}).to_sql("Empty_Table", conn, index=False)
pd.DataFrame({"Supplier_ID": ["S-1", "S-2"], "Data": [b"\x00\xFF", b"\x00\xFF"]}).to_sql("Valid_Table", conn, index=False)
conn.close()

# 6. XML: Broken Attributes & CDATA
xml_content = """<?xml version="1.0"?>
<Catalog>
    <Item ID="1"><Desc><![CDATA[Messy <Data> & Characters]]></Desc></Item>
    <Item><Desc>Missing ID attribute</Desc></Item>
</Catalog>"""
with open(os.path.join(TORTURE_DIR, "06_torture_logistics.xml"), "w") as f: f.write(xml_content)

# 7. SQL: Mojibake Encoding Rot
sql_mojibake = "CREATE TABLE Users (Name TEXT);\nINSERT INTO Users VALUES ('JosÃ©');\nINSERT INTO Users VALUES ('â‚¬100');\n"
with open(os.path.join(TORTURE_DIR, "07_torture_freight.sql"), "w", encoding="utf-8") as f: f.write(sql_mojibake)

# 8. TXT: Delimiter Collision (Commas inside Tab-Separated Data without quotes)
with open(os.path.join(TORTURE_DIR, "08_torture_disputes.txt"), "w") as f:
    f.write("ID\tReason\tStatus\n")
    f.write("1\tBroken, shattered, ruined\tPENDING\n")
    f.write("2\tLate\tDELIVERED\n")

print("\n[✅] ALL 17 MOCK FILES SUCCESSFULLY GENERATED!")
print(f"Directory: {BASE_DIR}")