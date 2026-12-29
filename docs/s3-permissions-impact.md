# Private S3 permissions impact

## Summary

`fac-private-s3` is one shared read/write credential binding used by the FAC
Django application and operational tooling. It should not be made read-only
without first providing a separate credential path for every write/list-delete
workflow.

The recommended security boundary is:

- keep the existing `fac-private-s3` binding for workflows that require writes;
- add a second, read-only binding or service key for SAR and other download
  flows;
- move only read and presigned-URL operations to the read-only credentials;
- keep backup, malware-response, resubmission, migration, maintenance, and
  administrative workflows on write-capable credentials.

The existing binding **must not** be made read-only until this separation is
complete and validated.

## Application workflows

| Workflow | S3 operations | Access required | Primary code |
| --- | --- | --- | --- |
| Workbook and PDF uploads | Django `FileField` upload/write | Write | `audit/models/files.py` and `audit/storages.py` |
| Workbook downloads | `HeadObject`, `GetObject` presigned URL | Read/list (`HeadObject` is object read) | `dissemination/file_downloads.py` |
| PDF and public-data downloads | `HeadObject`, `GetObject` presigned URL | Read/list | `dissemination/file_downloads.py`, `dissemination/views/download.py`, `audit/views/pre_dissemination_download_view.py` |
| Resubmission SAR copy | Copy object within bucket | Write | `dissemination/file_downloads.py`, `audit/views/upload_report_view.py` |
| Resubmission fixtures/test generation | Upload objects | Write | `audit/management/commands/generate_resubmissions.py` |
| Historical/multi-SAR comparison | Download objects | Read | `audit/viewlib/compare_two_submissions.py` |
| Workbook/SAR cleanup | Bulk delete | Delete/write | `dissemination/remove_workbook_artifacts.py`, `dissemination/remove_singleauditreport_pdf.py` |
| Malware scanning | Download/list objects for ClamAV | Read/list | `dissemination/management/commands/scan_bucket_files_for_viruses.py` |
| Maintenance mode | Head, put, and delete `runtime/MAINTENANCE_MODE` | Read and write/delete | `config/middleware.py` |
| Census historical migration | List/download CSV objects | Read/list | `census_historical_migration/management/commands/csv_to_postgres.py` |
| Operational S3 command | List/download/upload/delete, according to flags | Operation-dependent | `support/management/commands/fac_s3.py` |
| CSV export | Put objects | Write | `util/csv-export-to-s3/csv-export-to-s3.bash` |
| Private bucket backup/sync | Sync private bucket to `backups` | Source read/list and destination write | `fac-backup-util.sh` |

The Django default storage and private S3 storage classes are also backed by
this binding. In deployed environments, `STORAGES["default"]` uses
`S3PrivateStorage`, so any future default-storage save/delete/exists operation
is potentially write-capable and must remain on the writable credential set.

## What breaks if the existing binding becomes read-only

Making `fac-private-s3` read-only will immediately affect more than SAR
downloads:

- Excel and PDF submissions will fail to save.
- Resubmission SAR copy and upload operations will fail.
- Workbook and SAR cleanup will fail.
- Maintenance mode cannot be enabled or disabled.
- CSV export jobs cannot write objects.
- Operational upload/delete commands cannot perform their write operations.
- Private-bucket-to-backup synchronization may fail if it also uses the
  modified credentials for destination or source operations.
- Historical migration imports and malware scanning remain read-compatible,
  but only if they do not also depend on write operations.

Applications can partially or silently fail: boto3 calls may return
`AccessDenied`, Django `FileField.save()` may leave inconsistent database and
object state, and cleanup jobs may log failures while database records remain.
Tests that mock S3 must also verify the access-key policy and error behavior,
not just the operation call.

## Separate read-only credentials

A separate read-only credential set is supported by cloud.gov. Bind or create
a service key with `read_only: true`:

```bash
cf bind-service gsa-fac fac-private-s3 -c '{"read_only": true}'
cf create-service-key fac-private-s3 fac-private-s3-readonly-key \
  -c '{"read_only": true}'
```

The resulting credentials include `read_only: true` and allow object reads and
list operations. They return `AccessDenied` for writes, modifications,
deletions, or bucket-setting changes. Read-only binding requires a service plan
whose IAM policy supports this option; unsupported plans fail the bind/key
request instead of silently granting broader access.

When a read-only binding is added for the existing `fac-private-s3` instance,
both entries can retain `instance_name: fac-private-s3` in `VCAP_SERVICES`.
Application configuration must distinguish them using
`credentials.read_only`; it must not treat both entries as interchangeable.

## Recommended download credential split

The download-only path in `get_download_url()` and `file_exists()` should use
the read-only credential settings. Both currently call `HeadObject` and
presigned `GetObject`, so they do not need write or delete permissions.

Keep the existing settings for write workflows:

- `AWS_PRIVATE_ACCESS_KEY_ID`
- `AWS_PRIVATE_SECRET_ACCESS_KEY`
- `AWS_PRIVATE_STORAGE_BUCKET_NAME`

Add explicit download settings for the read-only binding:

- `AWS_PRIVATE_READ_ACCESS_KEY_ID`
- `AWS_PRIVATE_READ_SECRET_ACCESS_KEY`
- `AWS_PRIVATE_READ_STORAGE_BUCKET_NAME`
- `AWS_PRIVATE_READ_REGION_NAME`
- `AWS_PRIVATE_READ_ENDPOINT`

For backward compatibility during rollout, the read-only settings may initially
fall back to the existing writable credentials. This fallback should be removed
after the read-only binding is deployed to every environment. The `file_exists`
and `get_download_url` functions should create their clients from the read-only
settings only.

## Deployment changes

The private S3 service currently exists in all shared environment modules and
the app manifest binds it in each environment:

| Environment | Terraform app module | App manifest binding |
| --- | --- | --- |
| Development | `terraform/dev/dev.tf` | `backend/manifests/vars/vars-dev.yml` |
| Staging | `terraform/staging/staging.tf` | `backend/manifests/vars/vars-staging.yml` |
| Preview | `terraform/preview/preview.tf` | `backend/manifests/vars/vars-preview.yml` |
| Production | `terraform/production/production.tf` | `backend/manifests/vars/vars-production.yml` |

For each space:

1. Create or provision the read-only credential set for the
   `gsa-fac-private-s3` bucket:
   `cf bind-service gsa-fac fac-private-s3 -c '{"read_only": true}'`.
2. Restage `gsa-fac` so `VCAP_SERVICES` contains both writable and read-only
   credentials.
3. Confirm `settings.py` selected the entry whose credentials contain
   `read_only: true`.
4. Redeploy and verify that download, SAR, and public-data flows use the
   read-only credentials.
5. Run write smoke tests for upload, resubmission copy, maintenance toggling,
   and cleanup using the existing writable binding.
6. Rotate or restrict the existing writable credentials only after the
   read-only binding is healthy.

The Terraform module currently creates `fac-private-s3` as a `basic` S3 service
in `terraform/shared/modules/env/env.tf`. Terraform changes should preserve
that writable instance and add the read-only mechanism in the environment
module only when the provider/module supports an isolated policy.

## Validation and rollout

Before changing any existing binding:

- confirm every `AWS_PRIVATE_*` write caller identified above;
- add tests proving download URLs only require `HeadObject` and `GetObject`;
- add tests proving uploads, copies, and deletes use the writable credential
  settings;
- test the read-only credentials against the bucket with one denied write and
  one successful read;
- test pre-dissemination, one-time, public-data, workbook, and PDF downloads;
- test resubmission copy and SAR upload/delete;
- test maintenance mode enable/disable;
- test backup/sync and CSV export in a non-production space first;
- verify the deployed `VCAP_SERVICES` binding names and credential fields;
- monitor `AccessDenied` and S3 cleanup failures after rollout.

## Recommended implementation order

1. Add and bind read-only credentials in a non-production space.
2. Split settings and switch only download/presigned-URL code to read-only
   credentials.
3. Add focused tests for read-only credential use and writable workflows.
4. Repeat in staging and preview, then production.
5. After a stable rollback window, change or rotate the existing writable
   credentials and retain it only for write operations.
