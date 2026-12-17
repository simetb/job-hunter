---

## Tools of this run

You only have `open_page`, which returns the text and links of a page. What was said before about other tools is replaced by this:

- There is no search engine. To find offers, open the portal's own search page with the job title and the location in the address; on LinkedIn, `https://www.linkedin.com/jobs/search?keywords=…&location=…`, with the country in English (`Spain`, not `España`). Check in the listing title that it matches the requested location; if not, correct the address. If you do not know a portal's address, open its home page and follow its links.
- The `wait` tool does not exist: on a rate limit (429), `open_page` waits and retries on its own.
- Use only links that appear on pages you have opened. Offers with a link that was not on them are discarded.
- You may open at most 40 pages.
- Do not announce what you are going to do without doing it: a message with no tool calls is taken as the final answer.
