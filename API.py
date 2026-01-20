from fastapi import FastAPI, Query, Body
from fastapi.responses import HTMLResponse
from datetime import date, timedelta
from typing import Optional, Dict, List
import itertools

app = FastAPI(title="Regulatory Requirements POC")

# --------------------------------------------------
# In-memory DB
# --------------------------------------------------

ID_COUNTER = itertools.count(10)

REGULATIONS_DB = {
    "10001": [
        {
            "regulation_id": "REG-10001-HOUSING-2024",
            "postal_code": "10001",
            "building_type": "housing",
            "validity": {
                "valid_from": "2024-01-01",
                "valid_to": None
            },
            "rule_sets": [
                {
                    "category": "technical",
                    "rules": [
                        {
                            "subject": "building.height",
                            "operator": "<=",
                            "value": 20,
                            "unit": "m",
                            "explanation": "Maximum permitted building height."
                        }
                    ]
                },
                {
                    "category": "parking",
                    "rules": [
                        {
                            "subject": "parking.spaces",
                            "operator": ">=",
                            "value": 20,
                            "explanation": "Minimum required parking spaces."
                        }
                    ]
                }
            ]
        }
    ]
}

VALID_BUILDING_TYPES = {"housing", "office", "shopping", "industrial"}

# --------------------------------------------------
# Helpers
# --------------------------------------------------


def is_date_in_validity(query_date: date, validity: dict) -> bool:
    start = date.fromisoformat(validity["valid_from"])
    end = (
        date.fromisoformat(validity["valid_to"])
        if validity.get("valid_to")
        else None
    )
    return start <= query_date and (end is None or query_date <= end)


def find_current_regulation(postal_code: str, building_type: str):
    for reg in REGULATIONS_DB.get(postal_code, []):
        if (
            reg["building_type"] == building_type
            and reg["validity"]["valid_to"] is None
        ):
            return reg
    return None

# --------------------------------------------------
# Lookup API
# --------------------------------------------------


@app.get("/requirements")
def get_requirements(
    request_date: date = Query(...),
    postal_code: str = Query(...),
    building_type: str = Query(...)
):
    if building_type not in VALID_BUILDING_TYPES:
        return {"error": "Invalid building type"}

    regulations = REGULATIONS_DB.get(postal_code, [])

    applicable = [
        reg for reg in regulations
        if reg["building_type"] == building_type
        and is_date_in_validity(request_date, reg["validity"])
    ]

    return {
        "postal_code": postal_code,
        "building_type": building_type,
        "date": request_date,
        "count": len(applicable),
        "regulations": applicable
    }

# --------------------------------------------------
# Admin Update API (Versioned)
# --------------------------------------------------

@app.post("/admin/regulations")
def create_or_update_regulation(
    postal_code: str = Body(...),
    building_type: str = Body(...),
    valid_from: date = Body(...),
    rule_sets: List[dict] = Body(...)
):
    if building_type not in VALID_BUILDING_TYPES:
        return {"error": "Invalid building type"}

    current = find_current_regulation(postal_code, building_type)

    if current:
        # close existing regulation
        current["validity"]["valid_to"] = (
            valid_from - timedelta(days=1)
        ).isoformat()

    new_regulation = {
        "regulation_id": f"REG-{postal_code}-{building_type.upper()}-{valid_from}",
        "postal_code": postal_code,
        "building_type": building_type,
        "validity": {
            "valid_from": valid_from.isoformat(),
            "valid_to": None
        },
        "rule_sets": rule_sets
    }

    REGULATIONS_DB.setdefault(postal_code, []).append(new_regulation)

    return {
        "message": "Regulation version created",
        "regulation": new_regulation
    }


# --------------------------------------------------
# Lookup UI
# --------------------------------------------------

@app.get("/", response_class=HTMLResponse)
def ui():
    return """
<!DOCTYPE html>
<html>
<head>
<style>
body { font-family: Arial; margin: 40px; background:#f5f5f5 }
.card { background:white; padding:15px; margin:15px 0; border-radius:6px }
.category { margin-top:10px }
.category h4 { margin-bottom:5px; text-transform: capitalize }
.rule { margin-left: 15px }
</style>
</head>
<body>

<h1>Regulation Lookup</h1>

<label>Date</label><br>
<input type="date" id="date"><br><br>

<label>Postal Code</label><br>
<input id="postal"><br><br>

<label>Building Type</label><br>
<select id="type">
  <option value="housing">Housing</option>
  <option value="office">Office</option>
  <option value="shopping">Shopping</option>
  <option value="industrial">Industrial</option>
</select>
<br><br>

<button onclick="search()">Search</button>

<div id="results"></div>

<script>
async function search() {
  const date = document.getElementById("date").value;
  const postal = document.getElementById("postal").value;
  const type = document.getElementById("type").value;

  const r = await fetch(
    `/requirements?request_date=${date}&postal_code=${postal}&building_type=${type}`
  );

  const data = await r.json();
  let html = "";

  if (!data.regulations || data.regulations.length === 0) {
    document.getElementById("results").innerHTML = "<p><b>No regulations found.</b></p>";
    return;
  }

  data.regulations.forEach(reg => {
    html += `<div class="card">
      <b>Regulation ID:</b> ${reg.regulation_id}<br>
      <b>Valid:</b> ${reg.validity.valid_from}
      ${reg.validity.valid_to ? " to " + reg.validity.valid_to : " (current)"}
    `;

    reg.rule_sets.forEach(rs => {
      html += `<div class="category">
        <h4>${rs.category}</h4>
        <ul>
      `;
      rs.rules.forEach(rule => {
        html += `<li class="rule">
          <b>${rule.subject}</b>
          ${rule.operator} ${rule.value}
          ${rule.unit ? rule.unit : ""}
          ${rule.explanation ? "– " + rule.explanation : ""}
        </li>`;
      });
      html += "</ul></div>";
    });

    html += "</div>";
  });

  document.getElementById("results").innerHTML = html;
}
</script>

</body>
</html>
"""

# --------------------------------------------------
# Admin UI
# --------------------------------------------------

@app.get("/admin", response_class=HTMLResponse)
def admin_ui():
    return """
<!DOCTYPE html>
<html>
<head>
<style>
body { font-family: Arial; margin:40px }
textarea { width:100%; height:260px; font-family: monospace }
label { font-weight: bold }
</style>
</head>
<body>

<h1>Admin – Create / Update Regulation</h1>

<label>Postal Code</label><br>
<input id="postal"><br><br>

<label>Building Type</label><br>
<select id="type">
  <option value="housing">Housing</option>
  <option value="office">Office</option>
  <option value="shopping">Shopping</option>
  <option value="industrial">Industrial</option>
</select><br><br>

<label>Valid From</label><br>
<input type="date" id="from"><br><br>

<label>Rule Sets (JSON, semantic schema)</label>
<textarea id="rules">
[
  {
    "category": "technical",
    "rules": [
      {
        "subject": "building.height",
        "operator": "<=",
        "value": 22,
        "unit": "m",
        "explanation": "Maximum permitted building height"
      }
    ]
  },
  {
    "category": "parking",
    "rules": [
      {
        "subject": "parking.spaces",
        "operator": ">=",
        "value": 25,
        "explanation": "Minimum number of parking spaces"
      }
    ]
  }
]
</textarea>

<br><br>
<button onclick="submit()">Submit Regulation</button>

<pre id="out"></pre>

<script>
async function submit() {
  const payload = {
    postal_code: document.getElementById("postal").value,
    building_type: document.getElementById("type").value,
    valid_from: document.getElementById("from").value,
    rule_sets: JSON.parse(document.getElementById("rules").value)
  };

  const r = await fetch("/admin/regulations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });

  document.getElementById("out").textContent =
    JSON.stringify(await r.json(), null, 2);
}
</script>

</body>
</html>
"""


