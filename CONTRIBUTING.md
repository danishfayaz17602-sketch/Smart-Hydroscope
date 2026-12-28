# Contributing to HydroScope

## Development setup

- Python 3.12
- Node.js 20
- Docker Engine and Docker Compose (optional)

Start the API and frontend using the commands in the root README.

## Quality requirements

Before opening a pull request:

1. Run backend tests: `cd backend && PYTHONPATH=. pytest -q`.
2. Run frontend build: `cd frontend && npm install && npm run build`.
3. Add tests for new numerical methods, validation boundaries, and API behaviour.
4. State units, assumptions, limitations, and data provenance in code and documentation.
5. Do not commit real credentials, private datasets, or personally identifiable information.

## Engineering and data policy

- Keep hydrologic methods explicit and reproducible.
- Never silently interpolate missing rainfall or DEM data.
- Keep synthetic datasets clearly labelled as synthetic.
- Do not describe sensitivity scenarios as return-period events.
- Do not label an uncalibrated estimate as a forecast, warning, or design discharge.
- Include a reference or explanation for any newly introduced empirical equation or parameter.
- Treat DEM projection, resolution, vertical datum, nodata edges, and outlet placement as material assumptions.

## Pull request checklist

- [ ] Backend tests pass.
- [ ] Frontend production build passes.
- [ ] API inputs have validation and clear error responses.
- [ ] Units and model assumptions are documented.
- [ ] README and relevant API documentation are updated.
