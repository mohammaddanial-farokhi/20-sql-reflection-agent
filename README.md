# AI SQL Agent (Dual-LLM + External Feedback)

![Python](https://img.shields.io/badge/Python-3.12-blue.svg)
![SQLite](https://img.shields.io/badge/Database-SQLite-003B57.svg)
![OpenAI](https://img.shields.io/badge/API-OpenAI%20Compatible-412991.svg)
![Pandas](https://img.shields.io/badge/Pandas-Data%20Processing-150458.svg)
![Architecture](https://img.shields.io/badge/Architecture-Dual%20LLM-orange.svg)
![Task](https://img.shields.io/badge/Task-Text--to--SQL-success.svg)
![Reflection](https://img.shields.io/badge/Reflection-External%20Feedback-purple.svg)

---

## 🧠 About The Project

An end-to-end **AI SQL Agent** that converts natural language questions into SQLite queries, executes them against a relational database, and uses a second large language model (LLM) to review and refine the generated SQL.

The project implements a **Dual-LLM architecture** based on the **External Feedback reflection pattern**. The first model generates schema-aware SQL, while the second model independently evaluates its correctness, aggregation logic, filtering, and ordering. The original query is preserved when the reviewer accepts it, avoiding unnecessary rewriting.

The pipeline combines automatic database schema extraction, prompt engineering, SQL execution, structured feedback, and tabular result presentation using **Python**, **SQLite**, and **Pandas**.

---

## 🎯 Key Features

1. **Natural Language to SQL:** Translates user questions into SQLite-compatible queries using an LLM.
2. **Automatic Schema Extraction:** Retrieves table names, column types, row counts, primary keys, foreign keys, categorical values, and optional sample records.
3. **Schema-Aware Prompt Engineering:** Provides database context and SQLite-specific constraints to guide query generation.
4. **Dual-LLM Architecture:** Separates SQL generation from evaluation using two independently configured models.
5. **External Feedback & SQL Refinement:** Reviews generated SQL for concrete correctness or performance issues and retains the original query when accepted.
6. **Structured JSON Feedback:** Parses the reviewer's verdict, feedback, and refined SQL, falling back to the original query if parsing fails.
7. **SQL Execution & Validation:** Executes queries through SQLite and Pandas, with a basic SELECT/WITH statement filter and database error reporting.
8. **Dual Display Mode:** Presents query results as formatted terminal tables or styled HTML tables in Jupyter Notebook environments.
9. **Environment-Based Configuration:** Loads API credentials from a `.env` file and automatically adds `.env` to `.gitignore` if necessary.

---

## 📂 Project Structure

```text
.
├── data/
│   └── products.db             # SQLite database used by the example
│
├── main.py                     # SQL generation, execution & review pipeline
├── requirements.txt            # Python dependencies
├── .env                        # Local API configuration (not committed)
├── .gitignore                   # Git ignore rules
└── README.md
```

*The structure reflects the paths referenced in the supplied script and the recommended setup files. The contents of the database and helper module are not documented here because they were not supplied.*

---

## 📊 Database & Schema Extraction

The example uses a SQLite database located at `data/products.db`. The schema is discovered dynamically rather than hardcoded into the prompts.

| Schema Information | Description |
| :--- | :--- |
| **Tables & Row Counts** | Discovers user-defined tables and counts their records |
| **Columns & Data Types** | Extracts column names and declared SQLite types |
| **Primary Keys (PK)** | Identifies primary key columns |
| **Foreign Keys (FK)** | Includes declared relationships between tables |
| **Categorical Values** | Includes values and frequencies for low-cardinality text columns |
| **Sample Records** | Optionally includes example rows to provide additional context |

The `extract_prompt_schema()` function exposes the following defaults:

| Parameter | Value |
| :--- | :--- |
| `max_categories` | 12 distinct values per eligible text column |
| `max_sample` | 2 sample rows per table |
| `include_samples` | `True` |

---

## 🔄 Agent Workflow

```mermaid
flowchart TD
    A[SQLite Database] --> B[Database Schema Extraction]
    Q[Natural Language Question] --> C[SQL Prompt Engineering]
    B --> C
    C --> D[LLM 1: SQL Generation]
    D --> E[Execute Initial SQL]
    E --> F[Display Initial Results]
    F --> G[LLM 2: External Feedback]
    D --> G
    B --> G
    Q --> G
    G --> H{Reviewer Verdict}
    H -->|Accept| I[Preserve Original SQL]
    H -->|Improve| J[Use Refined SQL]
    H -->|Invalid JSON| I
    I --> K[Execute Final SQL]
    J --> K
    K --> L[Display Final Results]
```

1. **Schema Extraction:** Inspect the SQLite database and prepare a textual schema.
2. **SQL Generation:** Combine the user's question and schema into a prompt, then generate an initial query using the first model.
3. **Initial Execution:** Execute the generated query and display its results.
4. **External Review:** Send the question, original SQL, and database schema to the second model for evaluation.
5. **Query Refinement:** Preserve accepted SQL or use the revised query when the reviewer identifies a concrete issue.
6. **Final Execution:** Execute the final SQL and display the results alongside the reviewer's feedback.

The reviewer receives the original query and schema, not the actual execution results or database error messages.

---

## ⚙️ Model Configuration

| Parameter | SQL Generator | SQL Reviewer |
| :--- | :--- | :--- |
| **Configured Model** | DeepSeek V4.1 Flash 1017 (Standard) | GPT-4o-mini (2024-07-18) |
| **Role** | SQL generation | External feedback & refinement |
| **Temperature** | 0 | API/model default |
| **Output Format** | SQL query | JSON object |
| **API** | OpenAI-compatible Chat Completions | OpenAI-compatible Chat Completions |

The model names above follow the labels in the source code. The example uses provider-specific Arad model IDs configured through `MODEL_ID_1` and `MODEL_ID_2`. Both models can be replaced with compatible alternatives available through the configured API endpoint.

---

## 🧩 External Feedback & Reflection

The reviewer is instructed to assess the initial SQL using the following criteria:

- Correct metrics, aggregation, grouping, and filtering.
- Relevant output columns for interpreting the answer.
- Appropriate sorting and result limits.
- Valid SQLite syntax and schema-grounded identifiers.

The expected response follows this JSON structure:

```json
{
  "verdict": "accept",
  "feedback": "<reviewer's feedback>",
  "refined_sql": "<final SQL query>"
}
```

| Verdict | Action |
| :--- | :--- |
| `accept` | Preserve the original SQL verbatim |
| `improve` | Use the revised SQL returned by the reviewer |
| Invalid JSON | Fall back to the original SQL |

The refinement stage is designed to correct concrete issues rather than rewrite valid queries for stylistic reasons. This is a single review pass, not an iterative correction loop.

---

## 🚀 Usage

### 1. Install Dependencies

Use Python 3.9 or newer (the code uses `str.removeprefix`). Install the dependencies from the project's requirements file:

```bash
pip install -r requirements.txt
```

The visible script directly depends on `openai`, `pandas`, `python-dotenv`, and `ipython`. SQLite is included in Python's standard library. The local `utils/db_helpers.py` module must also be available; its dependencies should be checked separately.

### 2. Configure Environment Variables

Create a `.env` file in the project root:

```env
OPENAI_API_KEY=your_api_key
OPENAI_BASE_URL=https://your-provider-endpoint/v1
```

Set `OPENAI_BASE_URL` to your provider's actual OpenAI-compatible API base URL and configure both model IDs accordingly. Do not commit the `.env` file.

### 3. Configure the Database and Question

Set the database path and natural language question in `main.py`:

```python
SQL_PATH = "data/products.db"

user_question = (
    "Sort the colors by total sales in descending order, "
    "showing which one has the highest and which one has the lowest sales."
)
```

Ensure that the SQLite database exists and that the configured models are accessible.

### 4. Run the Agent

Execute the pipeline from the project root:

```bash
python main.py
```

The script generates and executes the initial SQL, prints the reviewer's feedback, and executes the final SQL query.

---

## 📈 Example Input & Output

**Input Question:**

> Sort the colors by total sales in descending order, showing which one has the highest and which one has the lowest sales.

**Expected Output:**

- Initial SQLite query generated by the first model.
- Initial query results displayed as a table.
- Review feedback from the second model.
- Final SQL query, either preserved or refined.
- Final query results displayed as a table, typically ordered by the requested sales metric.

The exact SQL, sales totals, and returned rows depend on the database schema and contents. No measured accuracy or execution results are claimed.

---

## ⚠️ Known Limitations

- **SQL Safety:** The current SELECT/WITH prefix check is not a complete security boundary. The database connection is not opened in read-only mode. Use a read-only connection and stronger statement validation before running generated SQL against sensitive databases.
- **Single-Pass Review:** The second model reviews the SQL and schema without access to the actual query results or execution errors. It cannot guarantee correctness or automatically retry failed queries.
- **Fixed Question:** The example question is configured in the source code; there is no interactive CLI or web application.
- **API Dependency:** Both generation and refinement depend on API access, provider availability, and model compatibility.
- **Data Privacy:** Schema metadata, categorical values, and sample rows may be sent to the configured API provider. Review or redact sensitive data before use.
- **SQL Dialect:** The prompts and execution pipeline are designed specifically for SQLite.
- **Response Formatting:** Unexpected Markdown fences or malformed model responses may prevent SQL execution. The review stage falls back to the original query when JSON parsing fails.

