# 47. Principles of data handling in the FAC

Date: Written 2025-07-08, Accepted 2026-11-09

It was lost in limbo for a little while.

## Status

Accepted

## Areas of impact

- [x]   Engineering
- [x]   Policy

## Related documents/links

* https://learn.microsoft.com/en-us/sql/relational-databases/security/ledger/ledger-overview?view=sql-server-ver17
* [https://gaoinnovations.gov/yellowbook/2024/system-of-quality-management.html#requirements-responding-to-identified-quality-management-deficiencies](https://gaoinnovations.gov/yellowbook/2024/system-of-quality-management.html#requirements-responding-to-identified-quality-management-deficiencies)
* AICPA Guide [AU-C-560](https://us.aicpa.org/content/dam/aicpa/research/standards/auditattest/downloadabledocuments/au-c-00560.pdf), specifically 560.15.
* [AU-C 320](https://us.aicpa.org/content/dam/aicpa/research/standards/auditattest/downloadabledocuments/au-c-00320.pdf)

## Context

In implementing *resubmission*, there is a natural question that arises: do we modify an existing record, or do we create a new record and link it to the original? This leads us to make three principled assertions about how we will proceed with resubmission.

In the context of **resubmission**, we will make the following assertions:

1. We never delete recorded/certified data.
2. We never change previously certified data.
3. We never edit/modify a disseminated record. We always re-disseminate.

This is in the context of **resubmission**. This is distinct from [curation](https://www.fac.gov/data/reliability/curation/), where the FAC might modify data (with an auditable trail) in order to correct errors in the data or otherwise improve the accuracy of the Federal record.  

### We never delete recorded/certified data

Once an audit is submitted and certified, we do not delete it. The act of resubmission may require the suppression or hiding of the original audit from public view, but it will not be *deleted*. This allows the FAC to compute what has changed from one resubmission to the next, as well as support the oversight process.

### We never change previously certified data

Internally, we will not modify a record in the database once certified. We may add or otherwise attach additional *metadata* to to the record. For example:

* If an audit is resubmitted, we may update the transition states of the original audit so that it is no longer in the `DISSEMINATED` state, but is instead now in a `RESUBMITTED` state.
* We may add information to a `resubmission_meta` column or similar that allows for tracking of connections between records and the like.

We will not, however, modify the substance of a record that is being resubmitted. Instead, we create a new record, and provide metadata/linkages between the records.

### We never edit/modify a disseminated record. We always re-disseminate.

In the event that we have "dissemination" tables or views for optimizing the user's experience, those tables are *never* considered the "source of truth." Instead, those tables should always be considered *derivative* of the original data.

Therefore, when an audit is resubmitted, we might:

1. Modify the metadata on the original record.
2. Create a new record for the resbumission.
3. Upon completion, re-disseminate both records.

This might have the effect of suppressing or removing from public view the original submission, and making public the resubmitted audit. 

This process may not be exactly what we implement, but the principle of treating all derivative tables and views as ephemeral is key. The "source of truth" is the data table(s) internal to the FAC.

## Decision

Given the above:

1. We never delete recorded/certified data.
2. We never change previously certified data.
3. We never edit/modify a disseminated record. We always re-disseminate.


## Consequences

There may be operational implications, but as a matter of principle, this decision maintains the integrity of the record of Single Audits. We are assured that data is not lost or modified in the resubmission process, meaning that we forsee no particular negative consequences to this decision. 
