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


CREATE OR REPLACE FUNCTION api_v1_1_0_functions.get_header(item text) RETURNS text
    AS $get_header$
    declare res text;
   	begin
    	SELECT (current_setting('request.headers', true)::json)->>item into res;
    	return res;
   end;
$get_header$ LANGUAGE plpgsql;

create or replace function api_v1_1_0_functions.get_api_key_uuid() returns TEXT
as $gaku$
declare uuid text;
begin
	select api_v1_1_0_functions.get_header('x-api-user-id') into uuid;
	return uuid;
end;
$gaku$ LANGUAGE plpgsql;

create or replace function api_v1_1_0_functions.has_tribal_data_access()
returns boolean
as $has_tribal_data_access$
DECLARE
    uuid_header UUID;
    key_exists boolean;
BEGIN

    SELECT api_v1_1_0_functions.get_api_key_uuid() INTO uuid_header;
    SELECT
        CASE WHEN EXISTS (
            SELECT key_id
            FROM public.dissemination_TribalApiAccessKeyIds taaki
            WHERE taaki.key_id = uuid_header::TEXT)
            THEN 1::BOOLEAN
            ELSE 0::BOOLEAN
            END
        INTO key_exists;
    RAISE INFO 'api_v1_1_0 has_tribal % %', uuid_header, key_exists;
    RETURN key_exists;
END;
$has_tribal_data_access$ LANGUAGE plpgsql STABLE;

CREATE OR REPLACE FUNCTION api_v1_1_0_functions.is_public_audit_or_authorized_user(is_public BOOLEAN)
RETURNS BOOLEAN AS $$
BEGIN
    RETURN (
        is_public = true
        OR
        (is_public = false AND api_v1_1_0_functions.has_tribal_data_access())
    );
END;
$$ LANGUAGE plpgsql STABLE;

CREATE OR REPLACE FUNCTION api_v1_1_0_functions.is_most_recent_audit_or_authorized_user(resubmission_status TEXT)
RETURNS BOOLEAN AS $$
BEGIN
    RETURN (
        resubmission_status is NULL
        OR
        resubmission_status = 'most_recent'
        OR
        api_v1_1_0_functions.has_tribal_data_access()
    );
END;
$$ LANGUAGE plpgsql STABLE;


-- In some environments the DB is a read-replica, so the write logic now lives in the Django view api.views.RequestFileAccessView.
-- Here we just redirect to that view, bringing along the JSON content that's needed for the view.
-- It's safe to remove this function in the future if users move to the Django URL directly.
CREATE OR REPLACE FUNCTION api_v1_1_0.request_file_access(
    report_id TEXT
) RETURNS JSON LANGUAGE plpgsql AS
$$
DECLARE
    -- Env var PGRST_APP_SETTINGS_APP_URL
    v_app_url TEXT := current_setting('app.settings.app_url', true);
    v_url TEXT;
BEGIN
    IF v_app_url IS NULL OR v_app_url = '' THEN
        RAISE EXCEPTION 'app.settings.app_url is not configured';
    END IF;

    -- This path will have to change if the Django view moves. So it goes when pointing to an outside app.
    v_url := rtrim(v_app_url, '/') || '/api/request_file_access';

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
