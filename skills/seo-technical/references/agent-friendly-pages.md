# Agent-friendly page audit reference

Last verified: 2026-07-31.

Google's AI optimization guidance explains that browser agents can interpret
pages through screenshots, the DOM, and the accessibility tree. These checks
measure whether an agent can understand and operate a page; they do not establish
a Google Search ranking factor or guarantee AI citation.

Primary source:

- Google AI optimization guide:
  https://developers.google.com/search/docs/fundamentals/ai-optimization-guide

## Audit checklist

### Semantic interaction

- Use `<button>` for actions and `<a href>` for navigation.
- Associate every form control with a visible label or accessible name.
- Avoid click-only `<div>` widgets. If unavoidable, provide a correct role,
  keyboard behavior, focusability, state, and name.
- Use meaningful landmarks such as `<nav>`, `<main>`, and `<article>`.

### Visual operability

- Keep essential actions visible, distinguishable, and unobscured.
- Use adequate target sizes and predictable layouts.
- Avoid transparent overlays or stale consent layers intercepting actions.
- Preserve layout stability so action locations do not move unexpectedly.

### DOM and accessibility-tree quality

- Give interactive nodes stable names and states.
- Ensure hidden elements are actually excluded from interaction.
- Prefer stable semantic attributes over generated class names as the only handle.
- Inspect the rendered accessibility tree, not raw HTML alone, for JavaScript apps.

## Executable audit

```bash
python scripts/agent_ux_check.py https://example.com --json
```

The runner uses the Phase-1 guarded renderer. Report DOM and accessibility-tree
coverage separately. If rendering or the tree is unavailable, record that portion
as `not_measured`; do not award a perfect score from missing data.

UCP is covered separately in the e-commerce reference. Emerging action protocols
must be verified against their current primary documentation before recommendations.
