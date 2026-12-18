locals {
  postgrest_name = "postgrest"

  # Used also in "logreview.tf" for some dashboards.
  dev     = var.cf_space.name == "dev" ? "fac-dev.app.cloud.gov" : ""
  preview = var.cf_space.name == "preview" ? "fac-preview.app.cloud.gov" : ""
  staging = var.cf_space.name == "staging" ? "fac-staging.app.cloud.gov" : ""
  prod    = var.cf_space.name == "production" ? "app.fac.gov" : ""
  app_url = coalesce(local.dev, local.preview, local.staging, local.prod)
}

resource "cloudfoundry_route" "postgrest" {
  space        = data.cloudfoundry_space.space.id
  domain       = data.cloudfoundry_domain.public.id
  host         = "fac-${var.cf_space.name}-${local.postgrest_name}"
  destinations = [{ app_id = cloudfoundry_app.postgrest.id }]
}

data "docker_registry_image" "postgrest" {
  name = "ghcr.io/gsa-tts/fac/postgrest:latest"
}

resource "cloudfoundry_app" "postgrest" {
  name         = local.postgrest_name
  org_name     = data.cloudfoundry_org.org.name
  space_name   = var.cf_space.name
  docker_image = "ghcr.io/gsa-tts/fac/postgrest@${data.docker_registry_image.postgrest.sha256_digest}"
  timeout      = 180
  memory       = var.postgrest_memory
  disk_quota   = "256M"
  instances    = var.postgrest_instances
  strategy     = "rolling"
  environment = {
    # In Production and Preview we use a multi-host URI to put the read-replica first.
    # We have the full URI for each DB, but for the reformat we construct it from components.
    # Format: postgres://user:pass@replica.host:port,primary.host:port/dbname?options
    PGRST_DB_URI : var.cf_space.name == "production" || var.cf_space.name == "preview" ? format(
      "postgres://%s:%s@%s:%s,%s:%s/%s?%s",
      data.external.postgrest.result.username,
      data.external.postgrest.result.password,
      data.external.postgrest.result.replica_host,
      data.external.postgrest.result.port,
      data.external.postgrest.result.host,
      data.external.postgrest.result.port,
      data.external.postgrest.result.db_name,
      # `target_session_attrs` is for all requests except for some overrides, like LISTEN
      # Further params can be added by appending "&param=option"
      # See https://www.postgresql.org/docs/current/libpq-connect.html#LIBPQ-PARAMKEYWORDS
      "target_session_attrs=read-only"
    ) : data.external.postgrest.result.uri
    PGRST_DB_SCHEMAS : "api_v1_1_0,api_v1_2_0,api_v1_3_0,api_v1_3_1,api_v1_3_2,admin_api_v1_1_0"
    PGRST_DB_ANON_ROLE : "anon"
    PGRST_JWT_SECRET : var.pgrst_jwt_secret
    PGRST_DB_MAX_ROWS : 20000
    PGRST_APP_SETTINGS_APP_URL : "https://${local.app_url}"
    PGRST_APP_SETTINGS_REQUEST_FILE_ACCESS_SECRET : var.request_file_access_secret
  }
  service_bindings = [{ service_instance = module.cg-logshipper.syslog_drain_name }]
  depends_on       = [module.cg-logshipper]
}

data "external" "postgrest" {
  program = ["bash", "${path.module}/postgrest-service-key.sh"]

  query = {
    org_name = var.cf_org_name
    space    = var.cf_space.name
  }
}
