# Section 1: Membership Application Pipeline

This pipeline processes hourly membership application batches for the e-commerce
membership workflow. It ingests all CSV files in the input folder, standardizes
the data, validates each application, creates membership IDs for successful
applications, and writes consolidated successful and unsuccessful outputs.

## Tech Stack

- Python
- Polars
- Apache Airflow

## Project Structure

```text
section-1/
├── airflow/
│   └── dags/
│       └── membership_applications_dag.py
├── output/
│   ├── successful/
│   └── unsuccessful/
├── scripts/
│   ├── contracts/
│   │   └── output_contract.yml
│   ├── modules/
│   │   └── common.py
│   ├── process_memberships.py
│   └── validate_outputs.py
├── tests/
│   ├── test_process_memberships.py
│   └── test_validate_outputs.py
├── requirements.txt
├── requirements-airflow.txt
└── README.md
```

- `airflow/dags/membership_applications_dag.py`: Airflow DAG that orchestrates
  the membership processing and output validation tasks.
- `output/`: Generated pipeline output. Successful and unsuccessful
  applications are written into partitioned `datestr=YYYYMMDD` folders.
- `scripts/process_memberships.py`: Main ETL script that reads application CSVs,
  standardizes fields, validates applications, generates membership IDs, and
  writes successful/unsuccessful outputs.
- `scripts/validate_outputs.py`: Validates generated outputs against the YAML
  data contract.
- `scripts/contracts/output_contract.yml`: Defines expected output paths,
  columns, required fields, and format rules.
- `scripts/modules/common.py`: Shared path and date helpers used by the Section
  1 scripts.
- `tests/`: Unit tests for the ETL and validation scripts.
- `requirements.txt`: Python dependencies for running the ETL scripts and tests.
- `requirements-airflow.txt`: Additional Airflow dependency reference for the
  orchestration environment.

## Python Versions

- ETL scripts: Python 3.10 to 3.13.
- Airflow orchestration: Python 3.10 to 3.12.
- Recommended full setup: Python 3.12.

Airflow 2.11 is not officially tested with Python 3.13. If you use Python 3.13,
the pipeline scripts can still run, but the Airflow webserver may fail to start.

## Input

Default input directory:
Input data will be found in the root folder
```bash
data/
```

Expected source columns:

```text
name,email,date_of_birth,mobile_no
```

The current source files are:

- `data/applications_dataset_1.csv`
- `data/applications_dataset_2.csv`

## Validation Rules

An application is successful only when all of these checks pass:

- `name` is present.
- `mobile_no` is exactly 8 digits.
- `date_of_birth` can be parsed and the applicant is strictly older than 18 as
  of `2022-01-01`.
- `email` is valid and its provider domain ends with `.com` or `.net`.

The pipeline supports these source birthday formats:

- `YYYY/MM/DD`
- `YYYY-MM-DD`
- `MM/DD/YYYY`
- `DD-MM-YYYY`

The output `date_of_birth` field is formatted as `YYYYMMDD`.

## Membership ID

Successful applications receive a `membership_id` in this format:

```text
<last_name>_<first_5_characters_of_sha256(YYYYMMDD)>
```

Example:

```text
Doe_80a1a
```

## Run Locally

From the repository root:

```bash
python -m venv .venv
.venv/bin/pip install -r section-1/requirements.txt
.venv/bin/python section-1/scripts/process_memberships.py
```

Polars is used because it gives this batch pipeline fast, typed CSV processing
while keeping the transformation code compact and readable.

Optional custom paths:

```bash
.venv/bin/python section-1/scripts/process_memberships.py \
  --input-dir data \
  --output-dir section-1/output \
  --partition-date 20260501
```

If `--partition-date` is not provided, the script uses today's date in
`YYYYMMDD` format.

## Output

Default output directory:

```bash
section-1/output/
```

Generated folders and files:

- `section-1/output/successful/datestr=YYYYMMDD/applications.csv`
- `section-1/output/unsuccessful/datestr=YYYYMMDD/applications.csv`

The `datestr=YYYYMMDD` folder follows a Hive-style partition convention so
downstream jobs can discover and query hourly batch outputs by processing date.
If a successful or unsuccessful result set has no rows, the corresponding CSV is
not written.

Successful output columns:

```text
membership_id,first_name,last_name,email,date_of_birth,mobile_no,source_file
```

Unsuccessful output columns:

```text
name,first_name,last_name,email,raw_date_of_birth,date_of_birth,mobile_no,above_18,membership_id,failure_reasons,source_file
```

The `failure_reasons` field is semicolon-delimited so analysts and downstream
engineers can quickly identify why an application failed.

## Data Contract

The output data contract is defined in:

```bash
section-1/scripts/contracts/output_contract.yml
```

It validates:

- Hive-style output paths using `datestr=YYYYMMDD`.
- Exact column names and column order for successful and unsuccessful outputs.
- Required fields for downstream consumption.
- Successful application formats for `membership_id`, `date_of_birth`,
  `mobile_no`, and `email`.
- Empty result behavior: when a successful or unsuccessful result set has no
  rows, the corresponding CSV should not be written.

Run contract validation after the pipeline:

```bash
.venv/bin/python section-1/scripts/validate_outputs.py --partition-date 20260501
```

Suggested local flow:

```bash
.venv/bin/python section-1/scripts/process_memberships.py --partition-date 20260501
.venv/bin/python section-1/scripts/validate_outputs.py --partition-date 20260501
```

## Airflow Orchestration

The Airflow DAG is defined in:

```bash
section-1/airflow/dags/membership_applications_dag.py
```

The DAG runs hourly and has two tasks:

- `process_memberships`: ingests, cleans, validates, and writes partitioned
  successful/unsuccessful outputs.
- `validate_outputs`: validates the generated partition against the YAML data
  contract.

The DAG uses Airflow's `{{ ds_nodash }}` execution date as the partition date,
so each run writes to `datestr=YYYYMMDD`.

Optional Airflow dependency file:

```bash
section-1/requirements-airflow.txt
```

When deploying the DAG, mount or copy this repository into the Airflow
environment and set:

```bash
export DE_ASSESSMENT_REPO_ROOT=/opt/airflow/DEAssesment
export DE_ASSESSMENT_PYTHON_BIN=python
```

If these environment variables are not set, the DAG defaults to:

```text
DE_ASSESSMENT_REPO_ROOT=/opt/airflow/DEAssesment
DE_ASSESSMENT_PYTHON_BIN=python
```

### Test Airflow Locally

From the root terminal, run the command to start Airflow:

```bash
make airflow-setup
make airflow-start
```

`make airflow-setup` creates `.venv-airflow`, installs Airflow with the official
constraints file, installs the pipeline dependencies, runs `airflow db migrate`,
and creates the local admin user if it does not already exist.

`make airflow-start` sets the local Airflow/DAG environment variables and starts
the local webserver and scheduler. The Makefile configures local tasks to run
through a fresh subprocess as your current user, which avoids macOS fork-related
task hangs.



If the UI does not open, first confirm whether the webserver is listening on
port `8080`:

```bash
lsof -nP -iTCP:8080 -sTCP:LISTEN
```




Open the Airflow UI at:

```text
http://localhost:8080
```

Use these local credentials:

```text
username: admin
password: admin
```

 The run should complete these tasks in order:

```text
process_memberships -> validate_outputs
```

After the DAG run finishes, check that partitioned outputs were created under:

```bash
section-1/output/successful/datestr=YYYYMMDD/
section-1/output/unsuccessful/datestr=YYYYMMDD/
```

## Unit Testing of ETL Scripts

Run the test suite from the repository root:

```bash
.venv/bin/pytest section-1/tests
```
