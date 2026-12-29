-- WARNING
-- Under PostgreSQL 12, the functions below work.
-- Under PostgreSQL 14, these will break.
--
-- Note the differences:
--
-- raise info 'Works under PostgreSQL 12';
-- raise info 'request.header.x-magic %', (SELECT current_setting('request.header.x-magic', true));
-- raise info 'request.jwt.claim.expires %', (SELECT current_setting('request.jwt.claim.expires', true));
-- raise info 'Works under PostgreSQL 14';
-- raise info 'request.headers::json->>x-magic %', (SELECT current_setting('request.headers', true)::json->>'x-magic');
-- raise info 'request.jwt.claims::json->expires %', (SELECT current_setting('request.jwt.claims', true)::json->>'expires');
--
-- To quote the work of Dav Pilkey, "remember this now."

CREATE EXTENSION IF NOT EXISTS pgcrypto;  -- Utilized for `encode()` below

CREATE OR REPLACE FUNCTION api_v1_3_2_functions.get_header(item text) RETURNS text
    AS $get_header$
    declare res text;
   	begin
    	SELECT (current_setting('request.headers', true)::json)->>item into res;
    	return res;
   end;
$get_header$ LANGUAGE plpgsql;

create or replace function api_v1_3_2_functions.get_api_key_uuid() returns TEXT
as $gaku$
declare uuid text;
begin
	select api_v1_3_2_functions.get_header('x-api-user-id') into uuid;
	return uuid;
end;
$gaku$ LANGUAGE plpgsql;

create or replace function api_v1_3_2_functions.has_tribal_data_access()
returns boolean
as $has_tribal_data_access$
DECLARE
    uuid_header UUID;
    key_exists boolean;
BEGIN

    SELECT api_v1_3_2_functions.get_api_key_uuid() INTO uuid_header;
    SELECT
        CASE WHEN EXISTS (
            SELECT key_id
            FROM public.dissemination_TribalApiAccessKeyIds taaki
            WHERE taaki.key_id = uuid_header::TEXT)
            THEN 1::BOOLEAN
            ELSE 0::BOOLEAN
            END
        INTO key_exists;
    RAISE INFO 'api_v1_3_2 has_tribal % %', uuid_header, key_exists;
    RETURN key_exists;
END;
$has_tribal_data_access$ LANGUAGE plpgsql STABLE;

CREATE OR REPLACE FUNCTION api_v1_3_2_functions.is_public_audit_or_authorized_user(is_public BOOLEAN)
RETURNS BOOLEAN AS $$
BEGIN
    RETURN (
        is_public = true
        OR
        (is_public = false AND api_v1_3_2_functions.has_tribal_data_access())
    );
END;
$$ LANGUAGE plpgsql STABLE;

CREATE OR REPLACE FUNCTION api_v1_3_2_functions.is_most_recent_audit_or_authorized_user(resubmission_status TEXT)
RETURNS BOOLEAN AS $$
BEGIN
    RETURN (
        resubmission_status is NULL
        OR
        resubmission_status = 'most_recent'
        OR
        api_v1_3_2_functions.has_tribal_data_access()
    );
END;
$$ LANGUAGE plpgsql STABLE;


-- In some environments the DB is a read-replica, so the write logic now lives in the Django view api.views.RequestFileAccessView.
-- To avoid shaking up the infra too much or interupting our users, we use a redirect here.
-- Django needs to be able to trust this redirect. It doesn't validate API keys directly, though it can validate API user tribal access.
-- To ensure a secure call, we sign a fresh token here and validate it in Django.
-- It's safe to remove this function in the future if users are moved to the Django URL directly. This will require API key validation in the app.
CREATE OR REPLACE FUNCTION api_v1_3_2.request_file_access(
    report_id TEXT
) RETURNS JSON LANGUAGE plpgsql STABLE AS
$$
DECLARE
    -- Env var PGRST_APP_SETTINGS_APP_URL
    v_app_url TEXT := current_setting('app.settings.app_url', true);
    -- Env var PGRST_APP_SETTINGS_REQUEST_FILE_ACCESS_SECRET (shared with Django app)
    v_secret TEXT := current_setting('app.settings.request_file_access_secret', true);
    v_key_id TEXT;
    v_exp BIGINT;
    v_sig TEXT;
    v_url TEXT;
BEGIN
    IF v_app_url IS NULL OR v_app_url = '' THEN
        RAISE EXCEPTION 'app.settings.app_url is not configured';
    END IF;
    IF v_secret IS NULL OR v_secret = '' THEN
        RAISE EXCEPTION 'app.settings.request_file_access_secret is not configured';
    END IF;

    -- Sign (key_id, report_id, exp_time) so Django can trust the redirect
    v_key_id := api_v1_3_2_functions.get_api_key_uuid();
    v_exp := extract(epoch FROM now())::BIGINT + 60;  -- 60s window
    v_sig := encode(
        hmac(v_key_id || '|' || report_id || '|' || v_exp::TEXT, v_secret, 'sha256'),
        'hex'
    );

    -- This path will have to change if the Django view moves. So it goes when pointing to an outside app.
    v_url := rtrim(v_app_url, '/') || '/api/request_file_access'
        || '?key_id=' || v_key_id
        || '&report_id=' || report_id
        || '&exp=' || v_exp::TEXT
        || '&sig=' || v_sig;

    PERFORM set_config('response.status', '307', true);
    PERFORM set_config(
        'response.headers',
        json_build_array(json_build_object('Location', v_url))::text,
        true
    );
    RETURN json_build_object('redirect', v_url);
END;
$$;

NOTIFY pgrst, 'reload schema';
