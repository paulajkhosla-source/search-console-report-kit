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

## More impressions but fewer clicks?

In the example, rain jackets got 9,496 more impressions while click-through fell from 6.20% to 4.06%. One way to explain the 341-click decline is to split the change between the two metrics.

```sh
python3 gsc_delta.py examples/Alpine-November.zip examples/Alpine-October.zip --breakdown --paths-only --top 3
```

| Page | From impressions | From CTR | Click change |
| --- | ---: | ---: | ---: |
| Rain jackets | +487 | −828 | −341 |
| Hiking backpacks | −175 | +1,161 | +986 |

Read the [worked output](examples/click-changes.md) or try the [interactive four-number calculator](https://serpfolio.paulajkhosla.chatgpt.site/tools/click-change?utm_source=github) without any files.

Clicks equal impressions times CTR as a fraction. Multiply the change in impressions by the mean of the two rates. Multiply the change in CTR by the mean of the two impression counts. The two amounts sum to the change in clicks. This is the midpoint method, also called the [Bennet decomposition](https://www.cnb.cz/export/sites/cnb/en/monetary-policy/.galleries/balance-of-payments-reports/balance_of_payments_report_2023.pdf_505502358.pdf#page=45). The kit rounds the impressions contribution to the nearest click, with ties away from zero. The remainder goes to CTR. A zero impression count in either period makes the breakdown unavailable.

For a client meeting, the free [Excel worksheet](https://serpfolio.paulajkhosla.chatgpt.site/tools/click-change?utm_source=github#worksheet) applies the same method to up to 20 **manually matched** items. Five fictional examples are included. The first row is rain jackets. Select row 2 on Review to see hiking backpacks.

Use this arithmetic to choose a follow-up. Check the mix of queries, devices and positions before changing the rain jackets page. Neither number proves what caused the change.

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
| `--breakdown` | Add whole-click contributions to the totals and each displayed match. JSON includes a `click_breakdown` object or `null` if CTR is undefined. |
| `--paths-only` | Match the original URLs, then show paths without domains, URL parameters or fragments. Separate URLs can share a displayed path. |
| `--no-pages` | Omit page URLs, including their parameters. |
| `--json` | Emit structured data, with CTR in percent. |

The default report can include complete URLs. Review it before sharing. Choose either `--paths-only` or `--no-pages` when appropriate. Paths can still contain private details. Neither option changes search terms included via `--queries`.

This script reads ZIP and CSV files. For a value-only Search Console Excel export, use the [browser import](https://serpfolio.paulajkhosla.chatgpt.site/?utm_source=github#import). The Excel worksheet above is a calculator with formulas, separate from the input files.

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
