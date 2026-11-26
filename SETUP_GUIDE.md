# Project Setup Guide

This guide walks you through setting up the **MySQL vs MongoDB Three-Way Design Benchmark** project, creating a Python virtual environment, installing dependencies from `requirements.txt`, and running the test suite.

---

## 1. Prerequisites

Before getting started, make sure you have the following installed:

* **Python**: Python 3.11+ (Python 3.11, 3.12, or 3.13)
* **Docker & Docker Compose**: Docker Desktop (v2+ with Compose v2)
* **Git**: (if cloning the repository)

Verify installations in your terminal:
```bash
python --version
docker --version
docker compose version
```

---

## 2. Setting Up the Virtual Environment

### Step 2.1: Open Terminal in Project Root
Navigate to the project root directory:
```bash
cd db-tradeoff-benchmark
```

### Step 2.2: Create a Virtual Environment
Create a clean virtual environment named `.venv`:

* **Windows (PowerShell / CMD)**:
  ```powershell
  python -m venv .venv
  ```
  *(Or specify the Python version explicitly if multiple are installed, e.g., `py -3.11 -m venv .venv`)*

* **Linux / macOS**:
  ```bash
  python3 -m venv .venv
  ```

---

## 3. Activating the Virtual Environment

Activate the environment depending on your operating system and shell:

* **Windows PowerShell**:
  ```powershell
  .\.venv\Scripts\Activate.ps1
  ```
  > **Note**: If you encounter an execution policy error (`running scripts is disabled on this system`), run:
  > ```powershell
  > Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
  > .\.venv\Scripts\Activate.ps1
  > ```

* **Windows Command Prompt (CMD)**:
  ```cmd
  .venv\Scripts\activate.bat
  ```

* **Linux / macOS (Bash / Zsh)**:
  ```bash
  source .venv/bin/activate
  ```

Once activated, your terminal prompt will show `(.venv)`.

---

## 4. Installing Requirements

### Step 4.1: Upgrade `pip`
Ensure pip, setuptools, and wheel are up to date:
```bash
python -m pip install --upgrade pip
```

### Step 4.2: Install Dependencies from `requirements.txt`

* **For Python 3.12 / 3.13+**:
  ```bash
  pip install -r requirements.txt
  ```

* **For Python 3.11**:
  Python 3.11 users should use `requirements-py311.txt` (which pins numpy 2.4.6 and scipy 1.17.1 to support Python 3.11, plus matplotlib):
  ```bash
  pip install -r requirements-py311.txt
  ```

---

## 5. Starting the Database Containers (Docker)

The project tests cross-engine equivalence and benchmark harnesses across MySQL 8.4 and MongoDB 8.0 replica set.

Start the containers using Docker Compose:
```bash
docker compose -f docker/docker-compose.yml up -d --wait mysql mongo
```

### Default Connection Endpoints:
* **MySQL 8.4**: `127.0.0.1:33061` (User: `root`, Password: `bench`, Database: `shop`)
* **MongoDB 8.0**: `127.0.0.1:27018` (Replica set: `rs0`)

### Verify Environment & Database Connectivity:
Run the environment verification script:
```bash
python scripts/check_env.py
```
This script confirms all required Python modules and verifies active connectivity to both MySQL and MongoDB.

To shut down the database containers when finished:
```bash
docker compose -f docker/docker-compose.yml down
```

---

## 6. Running Tests

The test suite is organized under the `tests/` directory and executed using `pytest`.

### 6.1. Unit Tests (No Database Required)
Fast unit tests testing workload generation, deterministic sampling, statistics, and query plan parsing:
```bash
python -m pytest tests/test_units.py -v
```

### 6.2. Full Test Suite (Containers Required)
Runs all tests, including cross-engine schema and operation equivalence and benchmark harness tests:
```bash
# Ensure containers are up first:
docker compose -f docker/docker-compose.yml up -d --wait mysql mongo

# Run all tests
python -m pytest tests -v
```

### 6.3. Individual Test Suites

* **Data & Operation Equivalence Tests**:
  Verifies that all three designs (MySQL Normalised, Mongo Referenced, Mongo Embedded) yield identical business logic outputs on all 7 benchmark operations:
  ```bash
  python -m pytest tests/test_equivalence.py -v
  ```

* **Harness & Metric Tests**:
  Verifies workload open-loop Poisson harness execution, rate limiting, and metrics:
  ```bash
  python -m pytest tests/test_harness.py -v
  ```

### Useful Pytest Flags:
* `-v`: Verbose output (lists each test name and result)
* `-q`: Quiet mode (concise summary)
* `-s`: Show stdout / print statements during test execution
* `-k "<expression>"`: Filter and run only tests matching a keyword (e.g. `python -m pytest -k "equivalence"`)
* `--tb=short`: Show compact traceback on failures

---

## 7. Quick Smoke Test (Running a Benchmark Sample)

To verify the benchmark pipeline end-to-end:

```bash
# Run a quick 10-second benchmark on the baseline tier
python -m bench.harness --design embedded --tier baseline --mix balanced --clients 8 --rate 50 --duration 10 --warmup 2 --load --out results/smoke_test.json
```

---

## 8. Summary of Commands Cheat Sheet

| Step | Command (PowerShell / Windows) | Command (Linux / macOS) |
|---|---|---|
| **Create venv** | `python -m venv .venv` | `python3 -m venv .venv` |
| **Activate venv** | `.\.venv\Scripts\Activate.ps1` | `source .venv/bin/activate` |
| **Install reqs** | `pip install -r requirements.txt` | `pip install -r requirements.txt` |
| **Start DBs** | `docker compose -f docker/docker-compose.yml up -d --wait mysql mongo` | `docker compose -f docker/docker-compose.yml up -d --wait mysql mongo` |
| **Check Env** | `python scripts/check_env.py` | `python scripts/check_env.py` |
| **Run Unit Tests** | `python -m pytest tests/test_units.py -v` | `python -m pytest tests/test_units.py -v` |
| **Run All Tests** | `python -m pytest tests -v` | `python -m pytest tests -v` |
| **Stop DBs** | `docker compose -f docker/docker-compose.yml down` | `docker compose -f docker/docker-compose.yml down` |

