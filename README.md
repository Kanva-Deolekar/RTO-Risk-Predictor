# AI-Based RTO Risk Predictor

A web application designed for **Indian D2C and e-commerce sellers** to predict the probability of an order resulting in **Return To Origin (RTO)** *before* it is shipped.

> **Current Stage:** Phase 1 — Project foundation, clean architecture, configuration, and minimal runnable Flask + Bootstrap 5 shell. Database connectivity, machine learning pipelines, visualizations, maps, and WhatsApp notifications will be implemented in subsequent phases.

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| **Frontend** | HTML5, CSS3, JavaScript (ES6+), Bootstrap 5 |
| **Backend** | Python, Flask (Application Factory + Blueprints) |
| **Database** | MongoDB Atlas (PyMongo) *(later phase)* |
| **Machine Learning** | Scikit-learn, Pandas, NumPy, XGBoost *(later phase)* |
| **Charts** | Chart.js *(later phase)* |
| **Maps** | Leaflet & OpenStreetMap *(later phase)* |
| **Notifications** | WhatsApp Cloud API *(later phase)* |

---

## Project Structure

```text
RTO-Predictor/
├── backend/                  # Flask backend (API, routing, future services/models)
│   ├── __init__.py           # Application factory (create_app) & error handlers
│   ├── extensions.py         # Placeholder for PyMongo, CORS, and future extensions
│   ├── routes/
│   │   ├── pages.py          # Serves frontend Jinja2 HTML pages
│   │   └── health.py         # Health-check API (GET /api/v1/health)
│   ├── services/             # Business logic layer (future phases)
│   ├── models/               # MongoDB data access / models (future phases)
│   └── utils/
│       └── responses.py      # Standardized JSON API response helpers
├── config/                   # Centralized backend environment configuration
│   └── settings.py           # Base, Development, Testing, Production configs
├── datasets/                 # Dataset storage (git-ignored contents)
│   ├── raw/                  # Original unmodified datasets
│   ├── processed/            # Cleaned & feature-engineered datasets
│   └── external/             # Reference datasets (e.g., Indian pincode zones)
├── frontend/                 # Decoupled frontend templates and static assets
│   ├── templates/
│   │   ├── base.html         # Shared Bootstrap 5 page layout
│   │   ├── partials/         # Reusable navbar and footer components
│   │   └── index.html        # Initial landing & live health status page
│   └── static/
│       ├── css/styles.css    # Custom styling layered on Bootstrap 5
│       ├── js/config.js      # Centralized frontend API/app configuration
│       ├── js/app.js         # Client-side initializer calling /api/v1/health
│       └── images/           # Static image assets
├── ml/                       # Machine learning workspace (later phase)
│   ├── artifacts/            # Saved model files (git-ignored)
│   ├── pipelines/            # Data preprocessing & feature engineering
│   ├── training/             # Model training & evaluation scripts
│   └── inference/            # Prediction wrapper for backend integration
├── tests/                    # Automated test suite
│   └── test_health.py        # Smoke tests for Flask app and health endpoint
├── .env.example              # Environment variable placeholders (safe to commit)
├── .gitignore                # Excludes venv, secrets, datasets, ML artifacts
├── app.py                    # Flask application entry point
├── requirements.txt          # Python dependency definitions
└── README.md                 # Project documentation & setup guide
```

---

## Setup Instructions

### Prerequisites
- Python **3.11+** (verified with Python 3.13.1)
- Git (optional, for version control)

### 1. Activate the Virtual Environment

A virtual environment (`venv/`) is created in the project root.

**Windows (PowerShell):**
```powershell
.\venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
source venv/bin/activate
```

*(If creating the virtual environment fresh: `python -m venv venv`)*

### 2. Install Dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Copy the example file to `.env` and fill in values as later phases are implemented:

```powershell
Copy-Item .env.example .env
```

> Never commit your `.env` file or real credentials to version control.

### 4. Run the Initial Application

```powershell
python app.py
```

By default, the server starts at:
- **Frontend:** `http://127.0.0.1:5000/`
- **Health Check API:** `http://127.0.0.1:5000/api/v1/health`

### 5. Run Smoke Tests

```powershell
pytest
```

---

## Planned Roadmap

1. **Phase 1 (Current):** Project structure, virtual environment, configuration, Flask + Bootstrap 5 shell.
2. **Phase 2:** Dataset analysis, preprocessing, feature engineering, and ML model training (Scikit-learn & XGBoost).
3. **Phase 3:** MongoDB Atlas integration via PyMongo (orders, predictions, seller settings).
4. **Phase 4:** Prediction API, order risk scoring UI, and risk-factor explanations.
5. **Phase 5:** Analytics dashboards (Chart.js) and pincode RTO heatmaps (Leaflet + OpenStreetMap).
6. **Phase 6:** Automated COD confirmation & alerts via WhatsApp Cloud API.

rto_admin
#BNfz26Je11D6eSXi