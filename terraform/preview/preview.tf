module "preview" {
  source = "../shared/modules/env"
  cf_space = {
    id   = data.cloudfoundry_space.space.id
    name = "preview"
  }
  new_relic_license_key      = var.new_relic_license_key
  new_relic_account_id       = var.new_relic_account_id
  new_relic_api_key          = var.new_relic_api_key
  pgrst_jwt_secret           = var.pgrst_jwt_secret
  request_file_access_secret = var.request_file_access_secret

  database_plan         = "medium-gp-psql-replica"
  postgrest_instances   = 1
  postgrest_memory      = "512M"
  swagger_instances     = 1
  https_proxy_instances = 1
  smtp_proxy_instances  = 1
  clamav_instances      = 1
  clamav_memory         = "2048M"
  clamav_fs_instances   = 1
  db_params = jsonencode(
    {
      "storage" : 50,
    }
  )
}

# Stuff used for apps in this space
data "cloudfoundry_org" "org" {
  name = var.cf_org_name
}

data "cloudfoundry_space" "space" {
  name = "preview"
  org  = data.cloudfoundry_org.org.id
}

# Lifecycle policy (60 day object expiration) has been added to this resource
# and is managed by the cloud.gov team, as we lack sufficient IAM privileges to add it ourselves. 
# See docs/retention.md for details on verifying or requesting changes to this policy.
module "preview-backups-bucket" {
  source = "github.com/gsa-tts/terraform-cloudgov//s3?ref=v2.5.0"

  cf_space_id  = data.cloudfoundry_space.space.id
  name         = "backups"
  s3_plan_name = "basic"
  tags         = ["s3"]
}
