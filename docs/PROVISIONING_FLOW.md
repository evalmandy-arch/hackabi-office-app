# Provisioning step design: `configure_flow_provider`

Status: design only (read-only). Belongs to the T1.5 provisioning steps
(`check / apply / verify / rollback`) and is executed through the cell agent's
allowlisted `site.set_config` operation, never by a shell script on the host.

## Purpose

Flow (the assistant app, `/flow`) needs a provider configuration per tenant:
which provider, its endpoint, model defaults and a secret. The step writes only
references and non-secret settings to the site; the secret goes to SecretStore
(T1.2) and the site holds its ref.

## Interface

```yaml
step: configure_flow_provider
inputs:
  tenant_id: t_xxxxxxxxxxxx
  provider: { name: openai-compatible, base_url: "https://<provider>" }
  secret_ref: "tenants/t_x/flow/provider-key"   # already written by a previous step
  models: { default: "<model>", fast: "<model>" }
check:
  - the site exists and Flow is installed
  - site config has flow_provider, flow_base_url, flow_models
apply:
  - site.set_config("flow_provider", provider.name)
  - site.set_config("flow_base_url", provider.base_url)
  - site.set_config("flow_models", models)
  - site.set_config("flow_api_key_ref", secret_ref)   # a reference, never the key
verify:
  - read the config back; all four values match
  - SecretStore.get(secret_ref) succeeds (without printing it)
rollback:
  - restore the previous values recorded in check (or unset them)
```

## Rules

- Idempotent: re-running with the same inputs changes nothing.
- The provider secret never appears in the site config, logs, job records or
  the registry - only `flow_api_key_ref`.
- The base URL is validated like a tenant app URL (public https, no loopback,
  no credentials in it).
- Failures are recorded on the Deployment Job with the step name; rollback
  restores the previous config.
- Quota/plan gating: the step refuses when the tenant's plan does not include
  the assistant, so a disabled app cannot be configured by mistake.
