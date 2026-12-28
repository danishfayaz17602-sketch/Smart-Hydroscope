# Security policy

## Supported deployment profile

HydroScope is an MVP decision-support application intended for local development and controlled evaluation. The default profile is a local demo. A single optional operator password gates FastAPI, including analysis history, the OpenAPI schema and docs. The static React shell and health check remain public. History is shared across the instance.

To enable the gate, set `HYDROSCOPE_PASSWORD` in a private environment or root `.env` before starting Compose. Use a unique random printable ASCII value of 16 or more characters. An unset or empty value disables the gate. Short and non-ASCII values block protected requests. Restart the API after rotation. When the browser challenges on the first API request, use username `operator`. The application does not create bearer tokens or store the password in frontend code.

[HTTP Basic authentication](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Authentication) needs a confidential transport. Use HTTPS outside loopback. Browsers may cache credentials. Do not use a shared browser profile. This gate provides no tenant isolation, individual audit trail or rate limiting.

The Docker Compose configuration binds the dashboard, API, and database ports to loopback by default. Do not change those bindings to public interfaces unless you first provide managed identity, HTTPS termination, network restrictions, request limits, secret management, and operational monitoring.

## Reporting a vulnerability

Do not publish credentials, private datasets, or exploit details in public issues. Contact the repository maintainer privately through GitHub's security reporting feature if it is enabled for this repository.

## Data handling

- Do not upload personal, confidential, or restricted datasets to a publicly exposed instance.
- Keep database passwords and deployment secrets outside source control.
- Synthetic rainfall and DEM datasets are examples only.
- Treat analysis history as potentially sensitive; the current MVP has no per-user access control.
