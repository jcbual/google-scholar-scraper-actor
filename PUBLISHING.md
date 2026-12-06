# Publishing and operations

## Prerequisites

- GitHub repository with the actor source as its root.
- Apify account and Apify CLI authentication.
- Apify Proxy access. Residential proxies are recommended for Google Scholar.
- A test input containing a small `maxItems` value.

## Pre-publish checks

```bash
python -m unittest discover -s tests -v
python -m compileall -q src tests
python -c "import json,pathlib; [json.loads(p.read_text()) for p in [*pathlib.Path('.actor').glob('*.json'),pathlib.Path('sample-input.json'),pathlib.Path('sample-output.json')]]"
```

Confirm:

- `searchQueries`, `profileUrls`, or `startUrls` is present.
- `maxItems` is no more than 10 for the smoke test.
- `proxyConfiguration.useApifyProxy` is enabled on Apify.
- The result dataset contains `PUBLICATION` records and one final `SUMMARY`.
- The run completes without CAPTCHA pages or unrecoverable source failures.

## Build and publish

From this repository:

```bash
apify login
apify push
```

The actor name is read from [.actor/actor.json](.actor/actor.json). Confirm the
new version and `latest` build tag in Apify Console after the upload.

## Store release checklist

1. Open the actor in Apify Console.
2. Verify the title, description, icon, README, input schema, output schema, and
   dataset view.
3. Enable the version you want to expose.
4. Set pricing and pay-per-event configuration intentionally before public
   release. This actor emits the `publication` event for each billed output.
5. Run the public sample input with a production proxy.
6. Confirm JSON, CSV, and Excel exports.
7. Publish the actor to Apify Store only after the smoke test succeeds.
8. Add a release note to `.actor/CHANGELOG.md`.

## Recommended production settings

- `concurrency`: `1` or `2`
- `maxRetries`: `3` to `4`
- `maxPagesPerSource`: appropriate to the requested data volume
- Apify residential proxies enabled
- Schedules staggered to avoid repeated simultaneous Scholar traffic

## Troubleshooting

### CAPTCHA or automated-traffic verification

Reduce `concurrency`, use residential proxies, stagger schedules, and inspect
the `source_reports` field in the final summary. Do not increase concurrency to
work around rate limiting.

### All sources failed

Check proxy entitlement, Scholar URL validity, network access, and the error
field in `source_reports`. Search URLs should point to
`https://scholar.google.com/scholar`; profiles must contain a `user` parameter.

### Missing publication attributes

Google Scholar omits fields on some result types. The actor preserves nullable
metadata instead of fabricating values. Confirm citation, venue, year, or
version data exists in the Scholar source page.

## Support policy

Google Scholar can change its HTML without notice. Treat parser regression as a
source-compatibility incident: save the failing fixture, add a focused parser
test, update selectors, and publish a patch version.
