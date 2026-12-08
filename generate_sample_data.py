"""
Generates a SYNTHETIC incident dataset for testing the Crime Hotspot console.
Coordinates are approximate city centres, not verified place coordinates.
Incidents are randomly placed around each centre. Do not use the output
for real planning, dispatch, or any decision about people.

Run:  python generate_sample_data.py
Output: sample_incidents.csv
"""
import numpy as np
import pandas as pd

rng = np.random.default_rng(42)

# (state, district, approximate city-centre lat, lon, relative incident volume)
PLACES = [
    ("Andhra Pradesh",     "Visakhapatnam", 17.6868, 83.2185, 1.0),
    ("Arunachal Pradesh",  "Papum Pare",    27.0844, 93.6053, 0.3),
    ("Assam",              "Kamrup Metro",  26.1445, 91.7362, 0.8),
    ("Bihar",              "Patna",         25.5941, 85.1376, 1.0),
    ("Chhattisgarh",       "Raipur",        21.2514, 81.6296, 0.7),
    ("Goa",                "North Goa",     15.4909, 73.8278, 0.4),
    ("Gujarat",            "Ahmedabad",     23.0225, 72.5714, 1.2),
    ("Haryana",            "Gurugram",      28.4595, 77.0266, 1.0),
    ("Himachal Pradesh",   "Shimla",        31.1048, 77.1734, 0.3),
    ("Jharkhand",          "Ranchi",        23.3441, 85.3096, 0.7),
    ("Karnataka",          "Bengaluru Urban", 12.9716, 77.5946, 1.5),
    ("Kerala",             "Thiruvananthapuram", 8.5241, 76.9366, 0.9),
    ("Madhya Pradesh",     "Bhopal",        23.2599, 77.4126, 0.9),
    ("Maharashtra",        "Mumbai",        19.0760, 72.8777, 2.0),
    ("Maharashtra",        "Pune",          18.5204, 73.8567, 1.2),
    ("Manipur",            "Imphal West",   24.8170, 93.9368, 0.3),
    ("Meghalaya",          "East Khasi Hills", 25.5788, 91.8933, 0.3),
    ("Mizoram",            "Aizawl",        23.7307, 92.7173, 0.2),
    ("Nagaland",           "Kohima",        25.6751, 94.1086, 0.2),
    ("Odisha",             "Khordha",       20.2961, 85.8245, 0.9),
    ("Punjab",             "Ludhiana",      30.9010, 75.8573, 0.9),
    ("Rajasthan",          "Jaipur",        26.9124, 75.7873, 1.1),
    ("Sikkim",             "Gangtok",       27.3389, 88.6065, 0.2),
    ("Tamil Nadu",         "Chennai",       13.0827, 80.2707, 1.5),
    ("Telangana",          "Hyderabad",     17.3850, 78.4867, 1.5),
    ("Tripura",            "West Tripura",  23.8315, 91.2868, 0.3),
    ("Uttar Pradesh",      "Lucknow",       26.8467, 80.9462, 1.6),
    ("Uttar Pradesh",      "Kanpur Nagar",  26.4499, 80.3319, 1.0),
    ("Uttarakhand",        "Dehradun",      30.3165, 78.0322, 0.5),
    ("West Bengal",        "Kolkata",       22.5726, 88.3639, 1.5),
    ("Delhi",              "New Delhi",     28.6139, 77.2090, 2.0),
]

CRIME_TYPES = [
    ("theft", 0.28), ("hurt", 0.18), ("cheating", 0.12), ("burglary", 0.12),
    ("robbery", 0.08), ("assault", 0.08), ("fraud", 0.07), ("snatching", 0.04),
    ("molestation", 0.03),
]

BASE_INCIDENTS = 120          # per unit of relative volume
START = pd.Timestamp("2021-01-01")
END = pd.Timestamp("2025-06-30")
SPREAD_DEG = 0.02             # about 2 km standard deviation

types, probs = zip(*CRIME_TYPES)
span_seconds = int((END - START).total_seconds())

rows = []
for state, district, lat, lon, volume in PLACES:
    n = int(BASE_INCIDENTS * volume)
    # Hotspot-like concentration: a few sub-centres per city
    centres = rng.normal([lat, lon], [SPREAD_DEG, SPREAD_DEG], size=(3, 2))
    pick = rng.integers(0, 3, size=n)
    jitter = rng.normal(0, SPREAD_DEG / 3, size=(n, 2))
    pts = centres[pick] + jitter

    ts = START + pd.to_timedelta(rng.integers(0, span_seconds, size=n), unit="s")
    crimes = rng.choice(types, size=n, p=probs)

    for i in range(n):
        rows.append({
            "latitude": round(pts[i, 0], 6),
            "longitude": round(pts[i, 1], 6),
            "timestamp": ts[i].strftime("%Y-%m-%d %H:%M:%S"),
            "crime_type": crimes[i],
            "area": f"{district} Zone {pick[i] + 1}",
            "state": state,
            "district": district,
        })

df = pd.DataFrame(rows).sample(frac=1, random_state=42).reset_index(drop=True)
df.to_csv("sample_incidents.csv", index=False)
print(f"Wrote {len(df):,} synthetic incidents across {df.state.nunique()} states to sample_incidents.csv")