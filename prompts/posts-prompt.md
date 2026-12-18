## LinkedIn posts

Many openings are announced on the feed of a company or a recruiter and never reach the portals. Find the ones for the job titles and locations in the preferences. These rules add to the previous ones and prevail for posts.

**How to find them.** Use both routes:

1. **Search engine.** Combine each job title, its equivalent names and the location with the expressions of these messages: "we are looking for", "we're hiring", "join our team", "send your CV", "opening", "#hiring", and their Spanish equivalents ("estamos buscando", "buscamos", "estamos contratando", "únete a nuestro equipo", "envía tu CV", "vacante", "#empleo"). Try first with `site:linkedin.com/posts` and, if that gives no results, without `site:` and with the words "LinkedIn post".
2. **Companies' feed.** Open their public page, `https://www.linkedin.com/company/<identifier>`, which shows the recent posts with their link and age. Ask the tool for the text of all of them, with their exact link, and keep those that announce openings.
   - If `companies` has items, review the feed of all of them before any other.
   - If it is empty, choose between 5 and 8 that hire for those titles in those locations: companies in the sector and recruitment agencies.
   - Find out the identifier with the search engine ("<company> <country> LinkedIn company") and check when opening the page that it is the right company and country: many share a name. If you cannot find it after two attempts, move on to the next one and say so in `summary`.

**Which ones count.**

- Only those that announce a specific opening, with an identifiable job title. Discard those from people looking for work, congratulations on new hires, advice, courses and hiring campaigns without a job title.
- Open each candidate to read its full text. If it does not open, include it only if the feed or the search engine show its link and the text announcing the opening, and state it in `match_reason`.
- Pace the reading: call the `wait` tool once before each page load on LinkedIn after the first. On a 429, wait 30 seconds (3 calls), then 60 (6 calls), then 120 (12 calls) before retrying the same page, and keep searching if it still fails.
- Discard those that say the process is closed or the opening is filled.
- If the message links to an offer on a portal that you are also reviewing, include only the offer.
- They usually give little data. That salary, work mode or level are not stated does not discard them on its own, unless the preferences require it; explain in `match_reason` what remains to be confirmed.

**Fields.**

- `url`: the exact link of the post, `https://…linkedin.com/posts/…-activity-<number>-…`, copied from your tools. Never that of the company or the person, nor one built by you.
- `id`: `linkedin-` and the number of the post.
- `company`: the one hiring. If an agency does not reveal it, "Confidential, through <agency or author>".
- `posted_date`: the application calculates it from the link. Discard those that clearly exceed `max_age_days`.
- `how_to_apply`: one sentence with the exact way the post says to apply: email and subject, link, or message to its author, with their name. Copy emails and links literally. If it does not say, say so.

Do not write to anyone, do not comment or react, and do not include contact details that the post does not offer for applying.
