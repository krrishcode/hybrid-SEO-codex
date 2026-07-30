# Universal Commerce Protocol audit reference

Last verified: 2026-07-31.

Universal Commerce Protocol (UCP) is an open protocol for commerce agents and
businesses. Treat it as an interoperability opportunity, not a Google Search
ranking factor, rich-result requirement, or universal merchant prerequisite.

Primary sources:

- Google merchant guide: https://developers.google.com/merchant/ucp
- Google UCP profile guide: https://developers.google.com/merchant/ucp/guides/ucp-profile
- Protocol documentation: https://ucp.dev

## Current discovery profile

Publish discovery at `/.well-known/ucp`. The current Google profile guide uses a
nested `ucp` object with a dated version, services, and capabilities. Consult the
live specification before deployment; the verified profile version was
`2026-04-08`.

```json
{
  "ucp": {
    "version": "2026-04-08",
    "services": {
      "shopping": {
        "endpoint": "https://api.example.com/ucp"
      }
    },
    "capabilities": {
      "dev.ucp.shopping.checkout": {
        "version": "2026-04-08"
      },
      "dev.ucp.common.identity_linking": {
        "version": "2026-04-08"
      }
    }
  }
}
```

Older early drafts used flat `version`, `merchant`, and capability arrays.
`scripts/ucp_check.py` reads both shapes for migration audits, but new
implementations should follow the live nested profile.

## Audit checks

1. `/.well-known/ucp` returns bounded valid JSON through Phase-1 safe acquisition.
2. The root and `ucp` fields use the documented object shape.
3. Version fields are non-empty and compared with the live dated spec.
4. Service endpoints use HTTPS and pass strict URL safety before optional probes.
5. Capability IDs, versions, spec links, and schema links are reported without
   inventing unsupported mandatory capabilities.
6. Missing UCP is an opportunity or `not_measured`, never a Critical finding.

Run:

```bash
python scripts/ucp_check.py https://store.example.com --json
python scripts/ucp_check.py https://store.example.com --probe-endpoints --json
```

Endpoint probing changes no remote state but does make network requests. Preserve
profile version, source URL, acquisition limitations, and Phase-2 evidence ID.
