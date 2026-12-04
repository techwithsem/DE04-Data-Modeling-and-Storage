-- 00_build_indexed_copy.sql: tests the "just add indexes" idea without touching clinical.
-- it copies the clinical tables into a schema called indexed_copy and adds the indexes
-- an analyst would add for the four questions. the queries are then run unchanged.
\set ON_ERROR_STOP on
drop schema if exists indexed_copy cascade;
create schema indexed_copy;
create table indexed_copy.encounters  as table clinical.encounters;
create table indexed_copy.diagnoses   as table clinical.diagnoses;
create table indexed_copy.procedures  as table clinical.procedures;
create table indexed_copy.billing     as table clinical.billing;
create table indexed_copy.specialties as table clinical.specialties;
alter table indexed_copy.encounters  add primary key (encounter_id);
alter table indexed_copy.diagnoses   add primary key (diagnosis_id);
alter table indexed_copy.procedures  add primary key (procedure_id);
alter table indexed_copy.billing     add primary key (billing_id);
alter table indexed_copy.specialties add primary key (specialty_id);
-- the indexes the "add indexes" camp would add
create index on indexed_copy.encounters (patient_id, admission_date);
create index on indexed_copy.encounters (specialty_id, admission_date);
create index on indexed_copy.diagnoses  (encounter_id);
create index on indexed_copy.procedures (encounter_id);
create index on indexed_copy.billing    (encounter_id);
analyze indexed_copy.encounters, indexed_copy.diagnoses, indexed_copy.procedures,
        indexed_copy.billing, indexed_copy.specialties;
select pg_size_pretty(sum(pg_indexes_size(c.oid))) as index_size
from pg_class c join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'indexed_copy' and c.relkind = 'r';
