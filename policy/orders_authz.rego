package orders_authz

import rego.v1

default allow := false

unknown_principal if {
	not input.principal
}

unknown_principal if {
	input.principal == null
}

unknown_principal if {
	input.principal.principal_id != input.request.principal_id
}

role_denied if {
	not unknown_principal
	input.principal.role != "agent"
}

action_denied if {
	not unknown_principal
	not role_denied
	input.request.action != "read"
}

resource_denied if {
	not unknown_principal
	not role_denied
	not action_denied
	input.request.resource != "orders_agent"
}

region_denied if {
	not unknown_principal
	not role_denied
	not action_denied
	not resource_denied
	input.principal.region == null
}

region_denied if {
	not unknown_principal
	not role_denied
	not action_denied
	not resource_denied
	input.request.region != input.principal.region
}

allow if {
	not unknown_principal
	not role_denied
	not action_denied
	not resource_denied
	not region_denied
}

reason := "UNKNOWN_PRINCIPAL" if unknown_principal
else := "ROLE_DENIED" if role_denied
else := "ACTION_DENIED" if action_denied
else := "RESOURCE_DENIED" if resource_denied
else := "REGION_DENIED" if region_denied
else := "ALLOW_REGION" if allow

region := input.principal.region if allow
