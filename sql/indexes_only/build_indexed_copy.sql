-- build_indexed_copy.sql: tests the "just add indexes" idea without touching clinical.
-- it copies the clinical tables into a schema called indexed_copy and adds the indexes
-- an analyst would add for the four questions. the four files in sql/before are then run unchanged against this schema (python scripts/bench.py --schema indexed_copy).
\set ON_ERROR_STOP on
-- this removes any old copy, so the test always starts clean.
drop schema if exists indexed_copy cascade;
create schema indexed_copy;
-- this copies the five tables the queries use; clinical itself is only read.
create table indexed_copy.encounters  as table clinical.encounters;
create table indexed_copy.diagnoses   as table clinical.diagnoses;
create table indexed_copy.procedures  as table clinical.procedures;
create table indexed_copy.billing     as table clinical.billing;
create table indexed_copy.specialties as table clinical.specialties;
-- this gives the copies the same primary keys as the originals.
alter table indexed_copy.encounters  add primary key (encounter_id);
alter table indexed_copy.diagnoses   add primary key (diagnosis_id);
alter table indexed_copy.procedures  add primary key (procedure_id);
alter table indexed_copy.billing     add primary key (billing_id);
alter table indexed_copy.specialties add primary key (specialty_id);
-- these are the indexes the "add indexes" side of the team would add.
create index on indexed_copy.encounters (patient_id, admission_date);
create index on indexed_copy.encounters (specialty_id, admission_date);
create index on indexed_copy.diagnoses  (encounter_id);
create index on indexed_copy.procedures (encounter_id);
create index on indexed_copy.billing    (encounter_id);
-- this updates the statistics so the database can plan with the new indexes.
analyze indexed_copy.encounters, indexed_copy.diagnoses, indexed_copy.procedures,
        indexed_copy.billing, indexed_copy.specialties;
-- this shows how much disk the indexes take, which is part of their cost.
select pg_size_pretty(sum(pg_indexes_size(c.oid))) as index_size
from pg_class c join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'indexed_copy' and c.relkind = 'r';
