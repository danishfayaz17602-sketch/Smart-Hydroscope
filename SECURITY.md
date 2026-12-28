# Security policy

## Supported deployment profile

HydroScope is an MVP decision-support application intended for local development and controlled evaluation. It does not implement user authentication, authorization, tenant isolation, audit identity, or rate limiting.

The Docker Compose configuration binds the dashboard, API, and database ports to loopback by default. Do not change those bindings to public interfaces unless you first add authentication, HTTPS termination, network restrictions, request limits, secret management, and operational monitoring.

## Reporting a vulnerability

Do not publish credentials, private datasets, or exploit details in public issues. Contact the repository maintainer privately through GitHub's security reporting feature if it is enabled for this repository.

## Data handling

- Do not upload personal, confidential, or restricted datasets to a publicly exposed instance.
- Keep database passwords and deployment secrets outside source control.
- Synthetic rainfall and DEM datasets are examples only.
- Treat analysis history as potentially sensitive; the current MVP has no per-user access control.
