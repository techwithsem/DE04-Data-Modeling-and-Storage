# Diagrams

Both diagrams use crow's foot notation. Read a line as a sentence. For example, "one patient has zero or more encounters".

## The clinical system, as it is

![ERD of the clinical system](erd/currentSystem.png)

## The reporting layer

![ERD of the reporting layer](erd/reportingLayer.png)

## Source code of the diagrams

The images above were drawn from the Mermaid code below. To change a diagram, edit its code, paste it into mermaid.live, and export a new PNG.

### 1. The clinical system, as it is

The database declares no relationships at all. Every line below is a link that exists only in the data. The label on each line says how often the data breaks it, measured on the shipped extract (138,688 encounters).

```mermaid
erDiagram
    PATIENTS     ||--o{ ENCOUNTERS : "has (95 encounters point to no patient)"
    PROVIDERS    ||--o{ ENCOUNTERS : "sees (240 encounters point to no provider)"
    DEPARTMENTS  |o--o{ ENCOUNTERS : "hosts (empty before 2025-07-01: 57,434 encounters)"
    SPECIALTIES  ||--o{ ENCOUNTERS : "copy written by front end (1,397 disagree with provider)"
    SPECIALTIES  ||--o{ PROVIDERS  : "is the specialty of"
    DEPARTMENTS  ||--o{ PROVIDERS  : "employs today (no history kept)"
    ENCOUNTERS   ||--o{ DIAGNOSES  : "has (2,806 encounters have none)"
    ENCOUNTERS   ||--o{ PROCEDURES : "has (54,152 encounters have none)"
    ENCOUNTERS   |o--o{ BILLING    : "is billed by (311 bills point to no encounter, 420 bills are copies)"

    PATIENTS {
        int patient_id PK
        text first_name
        text last_name
        date date_of_birth
        text sex "free text, 10 different codings"
        text city
        text region
        date registered_at
    }
    PROVIDERS {
        int provider_id PK
        text full_name
        int specialty_id
        int department_id "current only"
        text npi
        boolean active
        date hired_at
    }
    SPECIALTIES {
        int specialty_id PK
        text specialty_name
    }
    DEPARTMENTS {
        int department_id PK
        text department_name
        int hospital_id
        text hospital_name "repeated on every row"
    }
    ENCOUNTERS {
        int encounter_id PK
        int patient_id
        int provider_id
        int department_id "empty before upgrade"
        text visit_type
        date admission_date
        date discharge_date "empty if never closed"
        text admission_source
        text discharge_disposition
        int specialty_id "copy"
    }
    DIAGNOSES {
        int diagnosis_id PK
        int encounter_id
        text icd10_code "two spellings"
        text icd10_description
        boolean is_primary
        date diagnosed_at
    }
    PROCEDURES {
        int procedure_id PK
        int encounter_id
        text cpt_code
        text cpt_description
        date performed_at
        int provider_id
    }
    BILLING {
        int billing_id PK
        int encounter_id
        numeric charge_amount
        text payer_type
        date billed_at
        numeric paid_amount
        text payment_status
    }
```

### 2. The reporting layer

The centre of the design is `fact_encounter`, where one row is one real encounter. Around it are the lookups: specialty, department, and provider with history. The two link tables let an encounter have many diagnoses and many procedures without counting anything twice. Bills have their own fact table, because one encounter can have more than one bill. The four `agg_` tables hold the ready-made answers, and the refresh rebuilds them every night.

```mermaid
erDiagram
    DIM_SPECIALTY       ||--o{ FACT_ENCOUNTER      : "specialty of"
    DIM_DEPARTMENT      |o--o{ FACT_ENCOUNTER      : "where it happened"
    DIM_PROVIDER        |o--o{ FACT_ENCOUNTER      : "provider as they were on that date"
    PATIENT_MAP         ||--o{ FACT_ENCOUNTER      : "one master id per real person"
    FACT_ENCOUNTER      ||--o{ ENCOUNTER_DIAGNOSIS : "has"
    FACT_ENCOUNTER      ||--o{ ENCOUNTER_PROCEDURE : "has"
    DIM_DIAGNOSIS_CODE  ||--o{ ENCOUNTER_DIAGNOSIS : "names"
    DIM_PROCEDURE_CODE  ||--o{ ENCOUNTER_PROCEDURE : "names"
    FACT_ENCOUNTER      |o--o{ FACT_BILLING        : "is billed by"
    DIM_SPECIALTY       ||--o{ AGG_VOLUME_MONTH      : "q1"
    DIM_SPECIALTY       ||--o{ AGG_READMISSION_MONTH : "q3"
    DIM_SPECIALTY       |o--o{ AGG_REVENUE_MONTH     : "q4"
    DIM_DIAGNOSIS_CODE  ||--o{ AGG_DX_PX_PAIR        : "q2"
    DIM_PROCEDURE_CODE  ||--o{ AGG_DX_PX_PAIR        : "q2"
    REFRESH_LOG         ||--o{ DQ_CHECK              : "checks per run"

    FACT_ENCOUNTER {
        int encounter_id PK
        int master_patient_id
        int provider_key FK "version valid that day"
        int specialty_id FK
        int department_id FK
        text department_source "recorded, provider history, unknown"
        text visit_type
        date admission_month
        date discharge_date
        boolean readmitted_30d "brief's definition"
        boolean readmitted_strict_30d "recommended"
    }
    DIM_PROVIDER {
        int provider_key PK
        int provider_id
        int department_id
        date valid_from
        date valid_to
        boolean is_current
        text history_source "recorded, assumed, refresh"
    }
    PATIENT_MAP {
        int patient_id PK
        int master_patient_id
    }
    ENCOUNTER_DIAGNOSIS {
        int encounter_id PK
        text icd10_code PK "cleaned"
        boolean is_primary
    }
    ENCOUNTER_PROCEDURE {
        int encounter_id PK
        text cpt_code PK
    }
    FACT_BILLING {
        int billing_id PK
        int encounter_id
        int specialty_id
        date billed_month
        numeric charge_amount "sign fixed"
        numeric paid_amount
    }
    DIM_SPECIALTY {
        int specialty_id PK
        text specialty_name
    }
    DIM_DEPARTMENT {
        int department_id PK
        text department_name
        text hospital_name
    }
    DIM_DIAGNOSIS_CODE {
        text icd10_code PK
        text description
    }
    DIM_PROCEDURE_CODE {
        text cpt_code PK
        text description
    }
    AGG_VOLUME_MONTH {
        int specialty_id PK
        date month PK
        text visit_type PK "includes all"
        int encounters
        int distinct_patients
    }
    AGG_DX_PX_PAIR {
        text icd10_code PK
        text cpt_code PK
        int encounters
    }
    AGG_READMISSION_MONTH {
        int specialty_id PK
        date discharge_month PK
        int index_discharges
        int readmissions
        int strict_discharges
        int strict_readmissions
    }
    AGG_REVENUE_MONTH {
        int specialty_id PK "0 = no matching visit"
        date month PK
        numeric revenue
        numeric collected
    }
    REFRESH_LOG {
        int run_id PK
        text status
        date data_up_to
    }
    DQ_CHECK {
        int run_id PK
        text check_name PK
        int rows_found
    }
```
