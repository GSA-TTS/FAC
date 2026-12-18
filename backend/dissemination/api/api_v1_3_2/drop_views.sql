begin;
    drop table if exists api_v1_3_2.metadata;
    drop view if exists api_v1_3_2.general;
    drop view if exists api_v1_3_2.auditor;
    drop view if exists api_v1_3_2.federal_awards;
    drop view if exists api_v1_3_2.findings;
    drop view if exists api_v1_3_2.findings_text;
    drop view if exists api_v1_3_2.corrective_action_plans;
    drop view if exists api_v1_3_2.additional_ueis;
    drop view if exists api_v1_3_2.notes_to_sefa;
    drop view if exists api_v1_3_2.passthrough;
    drop view if exists api_v1_3_2.secondary_auditors;
    drop view if exists api_v1_3_2.additional_eins;
commit;

notify pgrst,
       'reload schema';
