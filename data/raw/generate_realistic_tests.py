import pandas as pd
import numpy as np
import random
import json
import sqlite3
from datetime import datetime, timedelta
import xml.etree.ElementTree as ET
import os

# --- DEFINE AND CREATE TARGET DIRECTORY ---
OUTPUT_DIR = os.path.join("data", "raw")
os.makedirs(OUTPUT_DIR, exist_ok=True)

print("🚀 Initializing High-Density Enterprise Data Generator...\n")

# --- 1. JSON: Nested Employee Data (15+ flattened columns) ---
print(f"Generating messy_employees.json in {OUTPUT_DIR}...")
employees = []
roles = ["Developer", "Manager", "developer", "HR", "H.R.", "Data Scientist", "N/A", None]
departments = ["Engineering", "engineering", "Sales", "HR", "Product", ""]
for i in range(1, 86):
    emp = {
        "emp_id": f"E-{str(i).zfill(3)}",
        "personal_info": {
            "name": f"User {i}" if random.random() > 0.05 else f"  User  {i}  ",
            "age": random.randint(22, 65) if random.random() > 0.1 else random.choice([-5, 150, None]),
            "gender": random.choice(["M", "F", "Other", "Unknown", None]),
            "marital_status": random.choice(["Single", "Married", "Divorced", ""])
        },
        "corporate_data": {
            "role": random.choice(roles), 
            "department": random.choice(departments),
            "manager_id": f"E-{str(random.randint(1, 20)).zfill(3)}" if random.random() > 0.1 else None,
            "salary": f"${random.randint(40, 150)},000" if random.random() > 0.1 else "Missing", 
            "hire_date": f"202{random.randint(0,3)}-0{random.randint(1,9)}-15",
            "remote_status": random.choice([True, False, "Hybrid", None])
        },
        "metrics": {
            "performance_score": random.uniform(1.0, 5.0) if random.random() > 0.05 else 99.9, # Outlier
            "training_hours": random.randint(0, 100),
            "vacation_days_left": random.randint(-5, 30) # Negative anomaly
        },
        "location": random.choice(["New York, NY", "NY", "San Francisco", "SF", "London", "LND", "Seoul", "SL"]) 
    }
    employees.append(emp)

with open(os.path.join(OUTPUT_DIR, 'messy_employees.json'), 'w') as f:
    json.dump(employees, f, indent=4)


# --- 2. Parquet: Sensor/IoT Logs (12 columns) ---
print(f"Generating sensor_logs.parquet in {OUTPUT_DIR}...")
dates = [datetime(2023, 1, 1) + timedelta(minutes=15*i) for i in range(100)]
sensor_data = {
    "log_id": [f"LOG_{i}" for i in range(100)],
    "timestamp": dates,
    "sensor_id": [random.choice(["S1", "S2", "S-1", "s2", "S_3"]) for _ in range(100)],
    "temperature_c": [random.uniform(20.0, 25.0) if random.random() > 0.1 else np.nan for _ in range(100)], 
    "humidity_pct": [random.uniform(40.0, 60.0) if random.random() > 0.08 else random.uniform(900.0, 1000.0) for _ in range(100)],
    "pressure_psi": [random.uniform(14.0, 15.0) for _ in range(100)],
    "vibration_hz": [random.uniform(50.0, 60.0) if random.random() > 0.05 else -100.0 for _ in range(100)],
    "voltage_v": [random.choice([12.0, 24.0, 5.0, np.nan]) for _ in range(100)],
    "battery_level": [random.randint(0, 100) for _ in range(100)],
    "firmware_version": [random.choice(["v1.0", "v1.1", "v2.0-beta", ""]) for _ in range(100)],
    "maintenance_req": [random.choice([True, False, None]) for _ in range(100)],
    "status_code": [str(random.randint(200, 500)) for _ in range(100)]
}
pd.DataFrame(sensor_data).to_parquet(os.path.join(OUTPUT_DIR, 'sensor_logs.parquet'))


# --- 3. Text Log File: Server Logs (10 columns) ---
print(f"Generating server_logs.txt in {OUTPUT_DIR}...")
ip_addresses = [f"192.168.1.{random.randint(1,255)}" for _ in range(15)] + [None]
with open(os.path.join(OUTPUT_DIR, 'server_logs.txt'), 'w') as f:
    headers = ["LogID", "IP_Address", "Session_ID", "Endpoint", "Method", "Protocol", "ResponseTime_ms", "Payload_Bytes", "User_Agent", "Error_Count"]
    f.write("\t".join(headers) + "\n") 
    for i in range(1, 96):
        ip = random.choice(ip_addresses)
        session = f"SESS-{random.randint(1000,9999)}"
        endpoint = random.choice(["/api/v1/data", "/home", "/login", "/api/v1/DATA", "/HOME"])
        method = random.choice(["GET", "POST", "PUT", "DELETE", "get"])
        protocol = random.choice(["HTTP/1.1", "HTTP/2", "HTTPS"])
        rt = random.randint(10, 500) if random.random() > 0.1 else "TIMEOUT" 
        payload = random.randint(100, 15000)
        ua = random.choice(["Mozilla/5.0", "Chrome/91.0", "Safari/537.36", "Unknown"])
        errors = random.randint(0, 5) if random.random() > 0.2 else random.choice(["N/A", "None"])
        
        row = [f"L{i}", str(ip), session, endpoint, method, protocol, str(rt), str(payload), ua, str(errors)]
        f.write("\t".join(row) + "\n")


# --- 4. SQLite Database: Inventory (11 columns) ---
print(f"Generating inventory.sqlite in {OUTPUT_DIR}...")
sqlite_path = os.path.join(OUTPUT_DIR, 'inventory.sqlite')
if os.path.exists(sqlite_path):
    os.remove(sqlite_path)
conn = sqlite3.connect(sqlite_path)
cursor = conn.cursor()
cursor.execute('''CREATE TABLE products (
    prod_id TEXT, prod_name TEXT, category TEXT, supplier_id TEXT, 
    price TEXT, cost TEXT, stock_level INTEGER, reorder_point INTEGER, 
    weight_kg REAL, hazard_class TEXT, warranty_months INTEGER
)''')
products = []
categories = ["Electronics", "Furniture", "Clothing", "Elec.", "Apparel"]
for i in range(1, 81):
    price = f"${random.uniform(10.0, 500.0):.2f}" if random.random() > 0.1 else random.choice(["FREE", "TBD"])
    cost = f"${random.uniform(5.0, 200.0):.2f}" if random.random() > 0.05 else None
    products.append((
        f"P{str(i).zfill(3)}",
        random.choice(categories) + f" Item {i}",
        random.choice(categories),
        f"SUP-{random.randint(1,10)}",
        price,
        cost,
        random.randint(0, 100) if random.random() > 0.1 else random.choice([-10, -50, None]),
        random.randint(10, 30),
        random.uniform(0.5, 50.0),
        random.choice(["None", "Flammable", "Fragile", ""]),
        random.choice([12, 24, 36, None])
    ))
cursor.executemany('INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?,?,?)', products)
conn.commit()
conn.close()


# --- 5. MySQL Dump (.sql): User Activity (10 columns) ---
print(f"Generating user_activity.sql in {OUTPUT_DIR}...")
with open(os.path.join(OUTPUT_DIR, 'user_activity.sql'), 'w') as f:
    f.write("CREATE TABLE `user_activity` (`activity_id` varchar(50), `emp_id` varchar(50), `login_date` varchar(50), `session_duration_sec` int, `action_type` varchar(50), `device_type` varchar(50), `os_version` varchar(50), `ip_address` varchar(50), `success_flag` varchar(10), `data_transferred_mb` float);\n")
    f.write("INSERT INTO `user_activity` VALUES ")
    values = []
    for i in range(1, 76):
        emp_id = f"E-{str(random.randint(1, 85)).zfill(3)}"  # Ties back to Employees JSON
        date_str = random.choice(["2023-10-01", "01/10/2023", "Oct 1st 2023", "2023.10.01"]) 
        duration = random.randint(30, 7200)
        action = random.choice(["Login", "View_Report", "Data_Export", "Logout"])
        device = random.choice(["Desktop", "Mobile", "Tablet", "unknown"])
        os_ver = random.choice(["Windows 11", "macOS 13", "iOS 16", "Android 13"])
        ip = f"10.0.0.{random.randint(1,255)}"
        success = random.choice(["1", "0", "True", "False"])
        data_mb = random.uniform(0.1, 50.0)
        
        values.append(f"('{i}', '{emp_id}', '{date_str}', {duration}, '{action}', '{device}', '{os_ver}', '{ip}', '{success}', {data_mb})")
    f.write(", ".join(values) + ";\n")


# --- 6. XML: Legacy Financial Data (12 columns) ---
print(f"Generating legacy_finance.xml in {OUTPUT_DIR}...")
root = ET.Element("FinancialRecords")
for i in range(1, 71):
    record = ET.SubElement(root, "Record")
    ET.SubElement(record, "TransactionID").text = f"TXN-{str(i).zfill(4)}"
    ET.SubElement(record, "Account_From").text = f"ACC-{random.randint(1000, 9999)}"
    ET.SubElement(record, "Account_To").text = f"ACC-{random.randint(1000, 9999)}"
    ET.SubElement(record, "Txn_Type").text = random.choice(["Wire", "ACH", "Check", "Internal"])
    
    if random.random() > 0.08:
        ET.SubElement(record, "Amount").text = f"{random.uniform(100.0, 5000.0):.2f}"
    
    ET.SubElement(record, "Currency").text = random.choice(["USD", "usd", "EUR", "eur", ""])
    ET.SubElement(record, "Tax_Rate").text = str(random.choice([0.05, 0.08, 0.15, np.nan]))
    ET.SubElement(record, "Processing_Fee").text = f"{random.uniform(1.0, 25.0):.2f}"
    ET.SubElement(record, "Auth_Code").text = f"AUTH-{random.randint(100,999)}"
    ET.SubElement(record, "Status").text = random.choice(["Completed", "Pending", "Failed", "COMPLETED"])
    ET.SubElement(record, "Cleared").text = random.choice(["true", "false", "1", "0", "Yes"])
    ET.SubElement(record, "Timestamp").text = f"2023-11-{random.randint(1,30):02d}T14:30:00Z"

tree = ET.ElementTree(root)
tree.write(os.path.join(OUTPUT_DIR, 'legacy_finance.xml'), encoding="utf-8", xml_declaration=True)


# --- 7. CSV: Messy Customer Data (14 columns) ---
print(f"Generating messy_customers.csv in {OUTPUT_DIR}...")
customer_data = []
for i in range(1, 101):
    phone = random.choice([
        f"{random.randint(100,999)}-{random.randint(100,999)}-{random.randint(1000,9999)}",
        f"({random.randint(100,999)}) {random.randint(100,999)}{random.randint(1000,9999)}",
        "N/A", ""
    ])
    customer_data.append({
        "CustomerID": f"C-{str(i).zfill(3)}",
        "FullName": f"Customer {i}" if random.random() > 0.05 else f"  customer {i}  ",
        "Email": f"cust{i}@example.com" if random.random() > 0.1 else None,
        "Phone": phone,
        "Address": f"{random.randint(100, 9999)} Main St",
        "City": random.choice(["Seattle", "seattle", "SEATTLE", "Boston", "Chicago", ""]),
        "State": random.choice(["WA", "MA", "IL", "Washington", None]),
        "ZipCode": random.choice([f"{random.randint(10000, 99999)}", f"{random.randint(1000, 9999)}", ""]),
        "Country": "USA",
        "SignupDate": random.choice([f"2023-05-{random.randint(1,28):02d}", f"05/{random.randint(1,28):02d}/2023"]),
        "Lifetime_Value": f"${random.uniform(100, 10000):.2f}",
        "Loyalty_Tier": random.choice(["Gold", "Silver", "Bronze", "None"]),
        "Support_Tickets": random.randint(0, 15),
        "Churn_Risk": random.choice([0.1, 0.5, 0.9, 99.9]) # Anomaly injected
    })
# Inject empty rows for structural anomalies
customer_data.extend([{k: None for k in customer_data[0].keys()} for _ in range(3)])
random.shuffle(customer_data)
pd.DataFrame(customer_data).to_csv(os.path.join(OUTPUT_DIR, 'messy_customers.csv'), index=False)


# --- 8. EXCEL: Multi-Sheet Sales Data (14 columns per sheet, 120 rows total) ---
print(f"Generating regional_sales.xlsx in {OUTPUT_DIR}...")
# Sheet 1: Q1 Sales
q1_data = []
for i in range(1, 61):
    q1_data.append({
        "OrderID": f"ORD-Q1-{i}",
        "CustomerID": f"C-{str(random.randint(1, 100)).zfill(3)}", # Ties to Customers CSV
        "ProductID": f"P{str(random.randint(1, 80)).zfill(3)}",     # Ties to Inventory DB
        "SalesRep_ID": f"E-{str(random.randint(1, 85)).zfill(3)}",  # Ties to Employees JSON
        "Region": random.choice(["North", "north", "NORTH", "South", "East"]),
        "Revenue": f"${random.uniform(500, 5000):.2f}" if random.random() > 0.05 else None,
        "Discount_Applied": f"{random.randint(0, 25)}%",
        "Shipping_Cost": random.uniform(10.0, 150.0),
        "Profit_Margin": random.uniform(0.1, 0.6),
        "UnitsSold": random.randint(1, 50) if random.random() > 0.05 else "Unknown",
        "Order_Date": f"2023-01-{random.randint(1, 28):02d}",
        "Delivery_Days": random.randint(1, 14),
        "Customer_Rating": random.choice([1, 2, 3, 4, 5, None]),
        "Return_Flag": random.choice(["Yes", "No", "0", "1"])
    })
df_q1 = pd.DataFrame(q1_data)

# Sheet 2: Q2 Sales (Formatting slightly skewed to test casting)
q2_data = []
for i in range(1, 61):
    q2_data.append({
        "OrderID": f"ORD-Q2-{i}",
        "CustomerID": f"C-{str(random.randint(1, 100)).zfill(3)}",
        "ProductID": f"P{str(random.randint(1, 80)).zfill(3)}",
        "SalesRep_ID": f"E-{str(random.randint(1, 85)).zfill(3)}",
        "Region": random.choice(["West", "WEST", "west", "South", "East"]),
        "Revenue": random.uniform(500, 6000) if random.random() > 0.05 else np.nan, 
        "Discount_Applied": random.choice([0.1, 0.2, 0.05, "N/A"]), # Decimals instead of %
        "Shipping_Cost": f"${random.uniform(10.0, 150.0):.2f}",     # String instead of float
        "Profit_Margin": random.uniform(0.1, 0.6),
        "UnitsSold": random.randint(1, 60) if random.random() > 0.05 else -1, # Anomaly
        "Order_Date": f"04/{random.randint(1, 28):02d}/2023",       # Different date format
        "Delivery_Days": random.randint(1, 14),
        "Customer_Rating": random.choice([1, 2, 3, 4, 5, "Missing"]),
        "Return_Flag": random.choice([True, False, None])
    })
df_q2 = pd.DataFrame(q2_data)

excel_path = os.path.join(OUTPUT_DIR, 'regional_sales.xlsx')
with pd.ExcelWriter(excel_path, engine='openpyxl') as writer:
    df_q1.to_excel(writer, sheet_name='Q1_Sales', index=False)
    df_q2.to_excel(writer, sheet_name='Q2_Sales', index=False)


print("\n✅ Enterprise Data Lake fully populated in 'data/raw'!")