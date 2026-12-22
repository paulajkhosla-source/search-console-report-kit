# Google Search Console report kit

Compare two Search Console exports on your laptop. Get a Markdown report or JSON with daily totals, matched page gains and losses, and warnings about mismatched filters and dates. The script uses Python 3.10+ with no dependencies, Google login or network calls.

[Open the sample report](examples/report.md) · [Copy the client brief](client-brief.md) · [Try the browser editor](https://serpfolio.paulajkhosla.chatgpt.site/?utm_source=github)

## Run the example

Download the kit or clone it. Open a terminal in the kit directory and run

```sh
python3 gsc_delta.py examples/Alpine-November.zip examples/Alpine-October.zip --queries --top 3
```

On Windows, use `py -3` in place of `python3`. Both examples contain fictional data for the same 30-day comparison.

| Metric | Nov 1–30 | Oct 2–31 | Change |
| --- | ---: | ---: | ---: |
| Clicks | 24,862 | 20,998 | +18.4% |
| Impressions | 482,160 | 429,450 | +12.3% |
| CTR | 5.16% | 4.89% | +0.27 pp |

> The hiking backpacks collection gained 986 clicks while rain jackets lost 341. Before changing the rain jackets page, check whether its impressions fell or a smaller share of searchers clicked through.

## Use your own exports

1. In Google Search Console, open **Performance → Search results**. Set the chart to Daily with Clicks and Impressions enabled. Leave Compare off.
2. Select the current period. Choose **Export → Download CSV** and save the ZIP.
3. Change only the dates and export the earlier period. Compare equal, complete periods when possible.
4. Pass the newer file first. Save output outside any shared repository and inspect it before sending.

```sh
python3 gsc_delta.py current.zip previous.zip > client-report.md
python3 gsc_delta.py current.zip previous.zip --no-pages --json > client-report.json
```

| Option | Effect |
| --- | --- |
| `--top N` | Show up to N gains and N losses per table, from 1 to 50. Default is 5. |
| `--queries` | Include matching search terms. These can be sensitive and are off by default. |
| `--no-pages` | Omit page URLs, including their parameters. |
| `--json` | Emit structured data, with CTR in percent. |

A daily `Chart.csv` works by itself. With ZIPs, the tool also reads the English Top pages, Top queries and Filter tables. It ignores other tables. Use original comma-separated UTF-8 files with ISO dates and English decimal points. Limits are 12 MiB per input, 24 MiB of CSV data per ZIP and 20,000 data rows per performance table.

## How to read it

- **Scope** — The daily chart supplies the totals. Google [limits rows in exported tables](https://support.google.com/webmasters/answer/12919797?hl=en) and [omits some queries](https://support.google.com/webmasters/answer/17011259?hl=en). Summing query or page rows can give different numbers.
- **Comparisons** — Page and query changes use exact matches. An absent item is counted separately. The exports do not establish that it had zero clicks.
- **CTR** — Total clicks divided by total impressions. A move from 4% to 5% is one percentage point. Percentage change from a zero baseline is left blank.
- **Position** — Approximate impression-weighted mean of the exported daily positions. A smaller number is better. Missing values on days with impressions leave this metric blank.
- **Review** — Compare the same property, search type and filters. The script can only check filters present in the files. A change in clicks by itself does not establish a cause or a change in revenue.

## Make a client report

The [free Serpfolio builder](https://serpfolio.paulajkhosla.chatgpt.site/?utm_source=github) accepts the same ZIPs, lets you edit the commentary and prints a PDF. The files are processed in your browser. See the [sample PDF](https://serpfolio.paulajkhosla.chatgpt.site/samples/alpine-report.pdf) or the [editable PowerPoint sample](https://serpfolio.paulajkhosla.chatgpt.site/samples/alpine-report.pptx).

[Serpfolio Studio](https://serpfolio.paulajkhosla.chatgpt.site/studio?utm_source=github) adds a portable offline editor, your logo, native PowerPoint export and a standalone web report. It costs $119 USD once for up to five people at one business, by invoice request. This repository contains the free kit only.

Run the checks with `python3 -m unittest discover -s tests`. The files here are MIT licensed. Please use fictional examples in bug reports. The kit was built with Codex for Serpfolio, an independent tool unaffiliated with Google.
