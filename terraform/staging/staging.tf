module "staging" {
  source = "../shared/modules/env"
  cf_space = {
    id   = data.cloudfoundry_space.space.id
    name = "staging"
  }
  new_relic_license_key      = var.new_relic_license_key
  new_relic_account_id       = var.new_relic_account_id
  new_relic_api_key          = var.new_relic_api_key
  pgrst_jwt_secret           = var.pgrst_jwt_secret
  request_file_access_secret = var.request_file_access_secret

  database_plan          = "medium-gp-psql"
  snapshot_database_plan = "medium-gp-psql"
  metabase_database_plan = "medium-gp-psql"
  postgrest_instances    = 1
  postgrest_memory       = "512M"
  swagger_instances      = 1
  https_proxy_instances  = 1
  smtp_proxy_instances   = 1
  clamav_instances       = 1
  clamav_memory          = "2048M"
  clamav_fs_instances    = 1
  autoscale_instance_min = 1
  autoscale_instance_max = 2
  db_params = jsonencode(
    {
      "storage" : 50,
    }
  )
  snapshot_db_params = jsonencode(
    {
      "storage" : 50,
    }
  )
  metabase_db_params = jsonencode(
    {
      "storage" : 25,
    }
  )
}

# Lifecycle policy (60 day object expiration) has been added to this resource
# and is managed by the cloud.gov team, as we lack sufficient IAM privileges to add it ourselves. 
# See docs/retention.md for details on verifying or requesting changes to this policy.
module "staging-backups-bucket" {
  source = "github.com/gsa-tts/terraform-cloudgov//s3?ref=v2.5.0"

  cf_space_id  = data.cloudfoundry_space.space.id
  name         = "backups"
  s3_plan_name = "basic"
  tags         = ["s3"]
}

data "cloudfoundry_org" "org" {
  name = var.cf_org_name
}

data "cloudfoundry_space" "space" {
  name = "staging"
  org  = data.cloudfoundry_org.org.id
}
